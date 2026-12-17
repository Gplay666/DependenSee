#!/usr/bin/env python3
"""Сборка системных пакетов DependenSee."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import math
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGING = ROOT / "packaging"
DIST = ROOT / "dist"
DEB_REVISION = "1"
DEB_IMAGE = "debian:trixie-slim"
RPM_IMAGE = "dependensee-rpm-builder"
IGNORED = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo")


def read_version() -> str:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return data["project"]["version"]


def source_files() -> list[Path]:
    files = [ROOT / "pyproject.toml", ROOT / "README.md", ROOT / "LICENSE"]
    for base in (ROOT / "backend" / "dependensee", ROOT / "frontend"):
        for path in sorted(base.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                if path.suffix not in {".pyc", ".pyo"}:
                    files.append(path)
    return files


def make_sdist(version: str, workdir: Path) -> Path:
    archive = workdir / f"dependensee-{version}.tar.gz"
    prefix = f"dependensee-{version}"
    with archive.open("wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as compressed:
            with tarfile.open(fileobj=compressed, mode="w") as tar:
                for path in source_files():
                    relative = path.relative_to(ROOT).as_posix()
                    info = tar.gettarinfo(str(path), arcname=f"{prefix}/{relative}")
                    info.uid = info.gid = 0
                    info.uname = info.gname = "root"
                    info.mtime = 0
                    with path.open("rb") as handle:
                        tar.addfile(info, handle)
    return archive


def file_hash(path: Path, algorithm: str = "sha256") -> str:
    digest = hashlib.new(algorithm)
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run(command: list[str], cwd: Path | None = None) -> None:
    subprocess.run(command, cwd=cwd, check=True)


def ensure_docker() -> None:
    if shutil.which("docker") is None:
        raise SystemExit("нужен docker или нативная утилита сборки пакетов")


def copy_tree(source: Path, destination: Path) -> None:
    shutil.copytree(source, destination, ignore=IGNORED, dirs_exist_ok=True)


def write_launcher(path: Path) -> None:
    path.write_text(
        "#!/usr/bin/python3\n"
        "import sys\n"
        "\n"
        "from dependensee.cli import main\n"
        "\n"
        "if __name__ == \"__main__\":\n"
        "    sys.exit(main())\n",
        encoding="utf-8",
    )
    path.chmod(0o755)


def write_dist_info(directory: Path, version: str) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "METADATA").write_text(
        "Metadata-Version: 2.4\n"
        "Name: dependensee\n"
        f"Version: {version}\n"
        "Summary: Интерактивная карта зависимостей пакетов Linux\n"
        "License-Expression: GPL-3.0-or-later\n"
        "Requires-Python: >=3.11\n"
        "Requires-Dist: fastapi>=0.115\n"
        "Requires-Dist: uvicorn>=0.30\n"
        "Description-Content-Type: text/markdown\n",
        encoding="utf-8",
    )
    (directory / "WHEEL").write_text(
        "Wheel-Version: 1.0\n"
        "Generator: dependensee-packaging\n"
        "Root-Is-Purelib: true\n"
        "Tag: py3-none-any\n",
        encoding="utf-8",
    )
    (directory / "entry_points.txt").write_text(
        "[console_scripts]\n"
        "DependenSee = dependensee.cli:main\n"
        "dependensee = dependensee.cli:main\n",
        encoding="utf-8",
    )
    (directory / "top_level.txt").write_text("dependensee\n", encoding="utf-8")


def normalize_tree(root: Path, executables: set[Path] | None = None) -> None:
    executables = executables or set()
    for path in root.rglob("*"):
        if path.is_dir():
            path.chmod(0o755)
        elif path in executables:
            path.chmod(0o755)
        else:
            path.chmod(0o644)


def build_arch(version: str, workdir: Path, dist: Path) -> Path:
    if shutil.which("makepkg") is None:
        raise SystemExit("для сборки пакета pacman нужен makepkg")
    if os.geteuid() == 0:
        raise SystemExit("makepkg нельзя запускать от имени root")

    sdist = make_sdist(version, workdir)
    build_dir = workdir / "arch"
    build_dir.mkdir()
    shutil.copy2(sdist, build_dir / sdist.name)

    pkgbuild = (PACKAGING / "arch" / "PKGBUILD").read_text(encoding="utf-8")
    pkgbuild = re.sub(r"^pkgver=.*$", f"pkgver={version}", pkgbuild, flags=re.MULTILINE)
    pkgbuild = re.sub(
        r"^sha256sums=\(.*\)$",
        f"sha256sums=('{file_hash(sdist)}')",
        pkgbuild,
        flags=re.MULTILINE,
    )
    (build_dir / "PKGBUILD").write_text(pkgbuild, encoding="utf-8")

    run(["makepkg", "--nodeps", "--noconfirm"], cwd=build_dir)
    packages = list(build_dir.glob("dependensee-*.pkg.tar.zst"))
    if len(packages) != 1:
        raise SystemExit("makepkg не создал пакет")
    target = dist / packages[0].name
    shutil.copy2(packages[0], target)
    return target


def build_deb(version: str, workdir: Path, dist: Path) -> Path:
    deb_work = workdir / "deb"
    staging = deb_work / "staging"
    site = staging / "usr" / "lib" / "python3" / "dist-packages"
    site.mkdir(parents=True)

    copy_tree(ROOT / "backend" / "dependensee", site / "dependensee")
    write_dist_info(site / f"dependensee-{version}.dist-info", version)

    bin_dir = staging / "usr" / "bin"
    bin_dir.mkdir(parents=True)
    write_launcher(bin_dir / "DependenSee")
    write_launcher(bin_dir / "dependensee")

    copy_tree(ROOT / "frontend", staging / "usr" / "share" / "dependensee" / "frontend")

    docs = staging / "usr" / "share" / "doc" / "dependensee"
    docs.mkdir(parents=True)
    shutil.copy2(ROOT / "README.md", docs / "README.md")
    shutil.copy2(PACKAGING / "debian" / "copyright", docs / "copyright")

    control = (PACKAGING / "debian" / "control").read_text(encoding="utf-8")
    control = re.sub(
        r"^Version: .*$",
        f"Version: {version}-{DEB_REVISION}",
        control,
        flags=re.MULTILINE,
    )
    installed_bytes = sum(path.stat().st_size for path in staging.rglob("*") if path.is_file())
    installed_size = max(1, math.ceil(installed_bytes / 1024))
    control = re.sub(
        r"^(Depends:.*)$",
        rf"\1\nInstalled-Size: {installed_size}",
        control,
        count=1,
        flags=re.MULTILINE,
    )

    control_dir = staging / "DEBIAN"
    control_dir.mkdir()
    (control_dir / "control").write_text(control, encoding="utf-8")

    checksums = []
    for path in sorted(staging.rglob("*")):
        if path.is_file() and not path.is_relative_to(control_dir):
            relative = path.relative_to(staging).as_posix()
            checksums.append(f"{file_hash(path, 'md5')}  {relative}")
    (control_dir / "md5sums").write_text("\n".join(checksums) + "\n", encoding="utf-8")

    normalize_tree(staging, executables={bin_dir / "DependenSee", bin_dir / "dependensee"})

    output_name = f"dependensee_{version}-{DEB_REVISION}_all.deb"
    output = deb_work / output_name
    if shutil.which("dpkg-deb"):
        run(["dpkg-deb", "--root-owner-group", "--build", str(staging), str(output)])
    else:
        ensure_docker()
        run(
            [
                "docker",
                "run",
                "--rm",
                "--platform",
                "linux/amd64",
                "-v",
                f"{deb_work}:/work",
                DEB_IMAGE,
                "dpkg-deb",
                "--root-owner-group",
                "--build",
                "/work/staging",
                f"/work/{output_name}",
            ]
        )

    target = dist / output_name
    shutil.copy2(output, target)
    return target


def build_rpm(version: str, workdir: Path, dist: Path) -> Path:
    sdist = make_sdist(version, workdir)
    rpm_work = workdir / "rpm"
    for name in ("BUILD", "RPMS", "SOURCES", "SPECS", "SRPMS", "BUILDROOT"):
        (rpm_work / name).mkdir(parents=True)
    shutil.copy2(sdist, rpm_work / "SOURCES" / sdist.name)

    spec = (PACKAGING / "rpm" / "dependensee.spec").read_text(encoding="utf-8")
    spec = re.sub(r"^Version:.*$", f"Version:        {version}", spec, flags=re.MULTILINE)
    spec_path = rpm_work / "SPECS" / "dependensee.spec"
    spec_path.write_text(spec, encoding="utf-8")

    if shutil.which("rpmbuild"):
        run(
            [
                "rpmbuild",
                "--define",
                f"_topdir {rpm_work}",
                "-ba",
                str(spec_path),
            ]
        )
    else:
        ensure_docker()
        inspect = subprocess.run(
            ["docker", "image", "inspect", RPM_IMAGE],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if inspect.returncode != 0:
            run(
                [
                    "docker",
                    "build",
                    "--platform",
                    "linux/amd64",
                    "-t",
                    RPM_IMAGE,
                    "-f",
                    str(PACKAGING / "rpm" / "Dockerfile"),
                    str(PACKAGING / "rpm"),
                ]
            )
        command = (
            "rpmbuild --define '_topdir /rpmbuild' -ba "
            "/rpmbuild/SPECS/dependensee.spec; status=$?; "
            f"chown -R {os.getuid()}:{os.getgid()} /rpmbuild; exit $status"
        )
        run(
            [
                "docker",
                "run",
                "--rm",
                "--platform",
                "linux/amd64",
                "-v",
                f"{rpm_work}:/rpmbuild",
                RPM_IMAGE,
                "sh",
                "-c",
                command,
            ]
        )

    packages = list((rpm_work / "RPMS").rglob("*.rpm"))
    if len(packages) != 1:
        raise SystemExit("rpmbuild не создал пакет")
    target = dist / packages[0].name
    shutil.copy2(packages[0], target)
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Сборка системных пакетов DependenSee")
    parser.add_argument(
        "targets",
        nargs="*",
        choices=("arch", "deb", "rpm"),
        help="форматы пакетов; по умолчанию собираются все",
    )
    args = parser.parse_args(argv)
    targets = args.targets or ["arch", "deb", "rpm"]
    version = read_version()
    DIST.mkdir(exist_ok=True)

    builders = {"arch": build_arch, "deb": build_deb, "rpm": build_rpm}
    outputs = []
    for target in targets:
        with tempfile.TemporaryDirectory(prefix=f"dependensee-{target}-") as temp:
            output = builders[target](version, Path(temp), DIST)
            print(f"Собран пакет: {output.relative_to(ROOT)}")
            outputs.append(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
