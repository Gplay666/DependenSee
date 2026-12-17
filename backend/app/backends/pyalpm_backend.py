import importlib.util
from pathlib import Path

from ..models import Inventory, Package
from .base import BackendUnavailable, PackageBackend, read_os_release

LOCAL_DB = Path("/var/lib/pacman/local")
PACMAN_CONF = Path("/etc/pacman.conf")


def read_repos() -> list[str]:
    if not PACMAN_CONF.is_file():
        return []

    repos = []
    for line in PACMAN_CONF.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if line.startswith("[") and line.endswith("]") and not line.startswith("[["):
            name = line[1:-1].strip()
            if name and name != "options":
                repos.append(name)
    return repos


class PyAlpmBackend(PackageBackend):
    id = "pyalpm"
    title = "Arch Linux (pyalpm)"
    source = "system"
    description = "Читает локальную базу pacman через libalpm."

    def available(self) -> tuple[bool, str]:
        if importlib.util.find_spec("pyalpm") is None:
            return False, "модуль pyalpm не установлен"
        if not LOCAL_DB.is_dir():
            return False, f"нет базы {LOCAL_DB}"
        return True, ""

    def load(self) -> Inventory:
        ok, reason = self.available()
        if not ok:
            raise BackendUnavailable(reason)

        import pyalpm

        handle = pyalpm.Handle("/", "/var/lib/pacman")
        localdb = handle.get_localdb()

        warnings = []
        repo_by_name = {}
        for repo in read_repos():
            try:
                syncdb = handle.register_syncdb(repo, 0)
            except Exception as exc:
                warnings.append(f"{repo}: {exc}")
                continue
            for package in syncdb.pkgcache:
                repo_by_name.setdefault(package.name, repo)

        packages = {}
        for package in localdb.pkgcache:
            packages[package.name] = Package(
                name=package.name,
                version=package.version or "",
                description=package.desc or "",
                size_bytes=int(package.isize or 0),
                manual=package.reason == 0,
                depends=list(package.depends or []),
                provides=list(package.provides or []),
                optdepends=list(package.optdepends or []),
                repository=repo_by_name.get(package.name, "local"),
                url=package.url or "",
                licenses=list(package.licenses or []),
                groups=list(package.groups or []),
            )

        return Inventory(
            packages=packages,
            backend=self.id,
            distro=read_os_release(),
            source=self.source,
            protected_roots=["base"],
            warnings=warnings,
            version_cmp=pyalpm.vercmp,
        )
