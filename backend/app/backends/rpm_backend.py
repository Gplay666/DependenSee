import fnmatch
import re
import shutil
import sqlite3
import subprocess
from pathlib import Path

from ..deps import parse_dep
from ..models import Inventory, Package
from ..versions import compare_rpm_versions
from .base import BackendUnavailable, PackageBackend, read_os_release

RPM_DB_DIRS = (Path("/var/lib/rpm"), Path("/usr/lib/sysimage/rpm"))
DNF_HISTORY = (Path("/var/lib/dnf/history.sqlite"), Path("/var/lib/dnf5/history.sqlite"))
DNF_PROTECTED_DIR = Path("/etc/dnf/protected.d")
DNF_CONF = Path("/etc/dnf/dnf.conf")
PACKAGE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]*$")

BASE_PROTECTED = (
    "filesystem",
    "glibc",
    "rpm",
    "rpm-libs",
    "dnf",
    "dnf5",
    "microdnf",
    "systemd",
    "bash",
    "coreutils",
    "sudo",
    "shadow-utils",
    "util-linux",
    "kernel",
    "kernel-core",
    "shim-x64",
    "grub2-common",
    "zypper",
    "libzypp",
    "openssl",
    "ca-certificates",
)

META_QUERY = (
    "PKG\t%{NAME}\t%{EPOCH}\t%{VERSION}\t%{RELEASE}\t%{SIZE}\t"
    "%{LICENSE}\t%{URL}\t%{GROUP}\t%{VENDOR}\t%{SUMMARY}\n"
)
REL_QUERY = (
    "PKG\t%{NAME}\n"
    "[REQ\t%{REQUIRENAME}\t%{REQUIREFLAGS:depflags}\t%{REQUIREVERSION}\n]"
    "[REC\t%{RECOMMENDNAME}\n]"
    "[SUG\t%{SUGGESTNAME}\n]"
)
PROV_QUERY = (
    "PKG\t%{NAME}\n"
    "[PROV\t%{PROVIDENAME}\t%{PROVIDEFLAGS:depflags}\t%{PROVIDEVERSION}\n]"
)


class RpmQueryParser:
    def parse(
        self,
        metadata: str,
        relations: str,
        provides: str,
        manual: set[str] | None = None,
    ) -> tuple[dict[str, Package], list[str], int]:
        records = self.metadata(metadata)
        requirements = self.relations(relations)
        provided = self.provides(provides)

        grouped: dict[str, list[dict[str, str]]] = {}
        for record in records:
            grouped.setdefault(record["name"], []).append(record)

        provider_names = set(grouped)
        for entries in provided.values():
            for entry in entries:
                name, _, _ = parse_dep(entry)
                if name:
                    provider_names.add(name)

        packages = {}
        merged = []
        dropped = 0

        for name, versions in grouped.items():
            best = versions[0]
            for candidate in versions[1:]:
                if compare_rpm_versions(_version(candidate), _version(best)) > 0:
                    best = candidate
            if len(versions) > 1:
                merged.append(name)

            package_relations = requirements.get(name, {})
            depends = []
            for spec in package_relations.get("requires", []):
                dep_name, _, _ = parse_dep(spec)
                if not dep_name or dep_name.startswith("rpmlib(") or dep_name == name:
                    continue
                if dep_name.startswith("/") and dep_name not in provider_names:
                    dropped += 1
                    continue
                if spec not in depends:
                    depends.append(spec)

            optdepends = []
            for spec in package_relations.get("recommends", []) + package_relations.get("suggests", []):
                if spec and spec not in optdepends:
                    optdepends.append(spec)

            size = _size_bytes(best.get("size", ""))
            if len(versions) > 1:
                size = sum(_size_bytes(record.get("size", "")) for record in versions)

            packages[name] = Package(
                name=name,
                version=_version(best),
                description=best.get("summary", ""),
                size_bytes=size,
                manual=manual is None or name in manual,
                depends=depends,
                provides=provided.get(name, []),
                optdepends=optdepends,
                repository=best.get("vendor") or "rpm",
                url=best.get("url", ""),
                licenses=[best["license"]] if best.get("license") else [],
                groups=[best["group"]] if best.get("group") else [],
            )

        warnings = []
        if merged:
            names = ", ".join(sorted(merged)[:5])
            if len(merged) > 5:
                names += f" и ещё {len(merged) - 5}"
            warnings.append(f"дубликаты пакетов объединены по имени: {names}")

        return packages, warnings, dropped

    def metadata(self, text: str) -> list[dict[str, str]]:
        records = []
        for line in text.splitlines():
            if not line.startswith("PKG\t"):
                continue
            parts = line.split("\t", 10)
            if len(parts) < 11:
                continue
            name = _clean(parts[1])
            if not name:
                continue
            records.append(
                {
                    "name": name,
                    "epoch": _clean(parts[2]),
                    "version": _clean(parts[3]),
                    "release": _clean(parts[4]),
                    "size": _clean(parts[5]),
                    "license": _clean(parts[6]),
                    "url": _clean(parts[7]),
                    "group": _clean(parts[8]),
                    "vendor": _clean(parts[9]),
                    "summary": _clean(parts[10]),
                }
            )
        return records

    def relations(self, text: str) -> dict[str, dict[str, list[str]]]:
        result: dict[str, dict[str, list[str]]] = {}
        current = None

        for line in text.splitlines():
            parts = line.split("\t")
            if parts[0] == "PKG":
                current = _clean(parts[1]) if len(parts) > 1 else ""
                if current:
                    result.setdefault(
                        current,
                        {"requires": [], "recommends": [], "suggests": []},
                    )
                continue

            if not current or len(parts) < 2:
                continue

            if parts[0] == "REQ" and len(parts) >= 4:
                spec = _relation(parts[1], parts[2], parts[3])
                if spec:
                    result[current]["requires"].append(spec)
            elif parts[0] == "REC" and len(parts) >= 2:
                name = _clean(parts[1])
                if name:
                    result[current]["recommends"].append(name)
            elif parts[0] == "SUG" and len(parts) >= 2:
                name = _clean(parts[1])
                if name:
                    result[current]["suggests"].append(name)

        return result

    def provides(self, text: str) -> dict[str, list[str]]:
        result: dict[str, list[str]] = {}
        current = None

        for line in text.splitlines():
            parts = line.split("\t")
            if parts[0] == "PKG":
                current = _clean(parts[1]) if len(parts) > 1 else ""
                if current:
                    result.setdefault(current, [])
                continue

            if not current or len(parts) < 4 or parts[0] != "PROV":
                continue

            spec = _relation(parts[1], parts[2], parts[3])
            if spec:
                result[current].append(spec)

        return result


class DnfHistoryReader:
    AUTO_REASONS = {1, 3, 4}
    PRESENT_ACTIONS = {1, 2, 4, 6, 9, 10}
    REMOVED_ACTIONS = {3, 5, 7, 8}
    REASON_CHANGE = 11

    def read(self, installed: set[str]) -> set[str] | None:
        for path in DNF_HISTORY:
            rows = self._rows(path)
            if not rows:
                continue
            present = self.replay(rows)
            if not present:
                continue
            manual = self.manual_packages(present, installed)
            if manual:
                return manual
        return None

    def replay(self, rows) -> dict[tuple[str, str, str, str, str], int]:
        present: dict[tuple[str, str, str, str, str], int] = {}

        for row in rows:
            if len(row) < 8:
                continue

            action = _integer(row[1])
            reason = _integer(row[2])
            name = str(row[3] or "")
            if not name or action is None or reason is None:
                continue

            key = (
                name,
                _text(row[4]),
                _text(row[5]),
                _text(row[6]),
                _text(row[7]),
            )
            if action in self.PRESENT_ACTIONS:
                present[key] = reason
            elif action in self.REMOVED_ACTIONS:
                present.pop(key, None)
            elif action == self.REASON_CHANGE and key in present:
                present[key] = reason

        return present

    def manual_packages(
        self,
        present: dict[tuple[str, str, str, str, str], int],
        installed: set[str],
    ) -> set[str]:
        user_names = {
            key[0] for key, reason in present.items() if reason not in self.AUTO_REASONS
        }
        auto_names = {
            key[0] for key, reason in present.items() if reason in self.AUTO_REASONS
        }
        auto_names -= user_names
        return set(installed) - auto_names

    def _rows(self, path: Path):
        if not path.is_file():
            return None

        connection = None
        try:
            connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
            return connection.execute(
                "SELECT ti.trans_id, ti.action, ti.reason, "
                "r.name, r.arch, r.epoch, r.version, r.release "
                "FROM trans_item ti "
                "JOIN rpm r ON r.item_id = ti.item_id "
                "JOIN trans t ON t.id = ti.trans_id "
                "WHERE ti.state = 1 AND t.state = 1 "
                "ORDER BY ti.trans_id, ti.id"
            ).fetchall()
        except sqlite3.Error:
            return None
        finally:
            if connection is not None:
                connection.close()


class RpmBackend(PackageBackend):
    id = "rpm"
    title = "RPM-дистрибутивы (rpm -qa)"
    source = "system"
    description = "Читает базу RPM; ручные пакеты — из истории DNF."

    def available(self) -> tuple[bool, str]:
        if shutil.which("rpm") is None:
            return False, "rpm не найден"
        if not any(path.is_dir() for path in RPM_DB_DIRS):
            return False, "нет базы RPM"
        return True, ""

    def load(self) -> Inventory:
        ok, reason = self.available()
        if not ok:
            raise BackendUnavailable(reason)

        metadata = self._query(META_QUERY)
        relations = self._query(REL_QUERY)
        provides = self._query(PROV_QUERY)

        parser = RpmQueryParser()
        installed = {record["name"] for record in parser.metadata(metadata)}
        manual, manual_warning = self._manual_packages(installed)
        packages, warnings, dropped = parser.parse(
            metadata,
            relations,
            provides,
            manual=manual,
        )
        if not packages:
            raise BackendUnavailable("rpm -qa не вернул пакеты")

        if manual_warning:
            warnings.insert(0, manual_warning)
        if dropped:
            warnings.append(f"не включены внешние зависимости RPM: {dropped}")

        protected = []
        for spec in read_protected_specs():
            if any(char in spec for char in "*?["):
                protected.extend(fnmatch.filter(packages, spec))
            elif spec in packages:
                protected.append(spec)

        return Inventory(
            packages=packages,
            backend=self.id,
            distro=read_os_release(),
            source=self.source,
            protected_roots=sorted(set(protected)),
            warnings=warnings,
            version_cmp=compare_rpm_versions,
        )

    def _query(self, query: str) -> str:
        try:
            result = subprocess.run(
                ["rpm", "-qa", "--qf", query],
                capture_output=True,
                text=True,
                timeout=60,
                env={"LC_ALL": "C", "LANG": "C", "PATH": "/usr/bin:/bin"},
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise BackendUnavailable(f"rpm -qa: {exc}") from exc

        if result.returncode != 0:
            raise BackendUnavailable(result.stderr.strip() or "rpm -qa завершился с ошибкой")
        return result.stdout

    def _manual_packages(self, installed: set[str]) -> tuple[set[str] | None, str]:
        if shutil.which("dnf5"):
            names = self._command_userinstalled("dnf5")
            if names:
                return names, ""

        names = DnfHistoryReader().read(installed)
        if names:
            return names, ""

        for executable in ("dnf", "dnf5"):
            if shutil.which(executable) is None:
                continue
            names = self._command_userinstalled(executable)
            if names:
                return names, ""

        return None, (
            "не удалось определить ручные пакеты (нет истории DNF): "
            "все пакеты считаются установленными вручную"
        )

    def _command_userinstalled(self, executable: str) -> set[str] | None:
        try:
            result = subprocess.run(
                [
                    executable,
                    "-q",
                    "repoquery",
                    "--installed",
                    "--userinstalled",
                    "--queryformat",
                    "%{name}\n",
                ],
                capture_output=True,
                text=True,
                timeout=25,
                env={"LC_ALL": "C", "LANG": "C", "PATH": "/usr/bin:/bin"},
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None

        if result.returncode != 0:
            return None

        names = {
            line.strip()
            for line in result.stdout.splitlines()
            if PACKAGE_NAME_RE.match(line.strip())
        }
        return names or None


def read_protected_specs() -> list[str]:
    specs = set(BASE_PROTECTED)

    if DNF_PROTECTED_DIR.is_dir():
        for path in sorted(DNF_PROTECTED_DIR.glob("*.conf")):
            try:
                lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                continue
            for line in lines:
                line = line.split("#", 1)[0].strip()
                if line:
                    specs.add(line)

    if DNF_CONF.is_file():
        try:
            lines = DNF_CONF.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            lines = []
        in_main = False
        for line in lines:
            stripped = line.strip()
            if stripped.startswith("[") and stripped.endswith("]"):
                in_main = stripped == "[main]"
                continue
            if not in_main or "=" not in line:
                continue
            key, _, value = line.partition("=")
            if key.strip() == "protected_packages":
                specs.update(
                    part for part in re.split(r"[\s,]+", value.strip()) if part
                )

    return sorted(specs)


def _version(record: dict[str, str]) -> str:
    version = record.get("version", "")
    release = record.get("release", "")
    base = f"{version}-{release}" if version and release else version
    epoch = record.get("epoch", "")
    if epoch and epoch != "0":
        return f"{epoch}:{base}"
    return base


def _relation(name: str, flags: str, version: str) -> str:
    name = _clean(name)
    flags = _clean(flags)
    version = _clean(version)
    if not name:
        return ""
    if name.startswith("rpmlib("):
        return ""
    if version and flags:
        return f"{name} {flags} {version}"
    return name


def _clean(value: str) -> str:
    value = (value or "").strip()
    return "" if value in ("(none)", "None") else value


def _size_bytes(value: str) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _integer(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _text(value) -> str:
    return "" if value is None else str(value)
