import os
import platform
import re
import shutil
import subprocess
from pathlib import Path

from ..deps import parse_dep, split_alternatives
from ..models import Inventory, Package
from ..versions import compare_debian_versions
from .base import BackendUnavailable, PackageBackend, read_os_release

STATUS = Path("/var/lib/dpkg/status")
EXTENDED_STATES = Path("/var/lib/apt/extended_states")
ARCH_RESTRICTION_RE = re.compile(r"\[[^\]]*\]|<[^>]*>")
ARCH_ALIASES = {
    "x86_64": "amd64",
    "aarch64": "arm64",
    "i386": "i386",
    "i686": "i386",
    "armv7l": "armhf",
    "ppc64le": "ppc64el",
    "s390x": "s390x",
}


class DpkgStatusParser:
    def records(self, text: str) -> list[dict[str, list[str]]]:
        records = []
        current: dict[str, list[str]] = {}
        key = None

        for line in text.splitlines():
            if not line.strip():
                if current:
                    records.append(current)
                    current = {}
                    key = None
                continue

            if line[0].isspace():
                if key:
                    current.setdefault(key, []).append(line.strip())
                continue

            if ":" not in line:
                continue

            key, _, value = line.partition(":")
            key = key.strip()
            current.setdefault(key, []).append(value.strip())

        if current:
            records.append(current)

        return records

    def value(self, record: dict[str, list[str]], key: str) -> str:
        return " ".join(record.get(key, [])).strip()

    def first(self, record: dict[str, list[str]], key: str) -> str:
        values = record.get(key, [])
        return values[0].strip() if values else ""

    def parse(
        self,
        text: str,
        auto: set[tuple[str, str]] | None = None,
        native: str = "",
    ) -> tuple[dict[str, Package], list[str]]:
        packages: dict[str, Package] = {}
        arches: dict[str, str] = {}
        merged: set[str] = set()

        for record in self.records(text):
            package = self._package(record, auto)
            if package is None:
                continue

            arch = self.value(record, "Architecture") or "all"
            previous = packages.get(package.name)
            if previous is None:
                packages[package.name] = package
                arches[package.name] = arch
                continue

            merged.add(package.name)
            previous_arch = arches[package.name]
            prefer_new = bool(native) and arch == native and previous_arch != native
            preferred = package if prefer_new else previous
            other = previous if prefer_new else package

            preferred.size_bytes += other.size_bytes
            preferred.depends = _unique(preferred.depends + other.depends)
            preferred.provides = _unique(preferred.provides + other.provides)
            preferred.optdepends = _unique(preferred.optdepends + other.optdepends)
            preferred.manual = preferred.manual or other.manual
            preferred.pinned = preferred.pinned or other.pinned
            preferred.essential = preferred.essential or other.essential

            packages[package.name] = preferred
            if prefer_new:
                arches[package.name] = arch

        warnings = []
        if merged:
            names = ", ".join(sorted(merged)[:5])
            if len(merged) > 5:
                names += f" и ещё {len(merged) - 5}"
            warnings.append(f"несколько архитектур объединены по имени: {names}")

        return packages, warnings

    def _package(self, record: dict[str, list[str]], auto: set[tuple[str, str]] | None) -> Package | None:
        name = self.value(record, "Package")
        status = self.value(record, "Status").split()
        if not name or not status or status[-1] != "installed":
            return None

        arch = self.value(record, "Architecture") or "all"
        priority = self.value(record, "Priority").lower()
        essential = (
            self.value(record, "Essential").lower() == "yes"
            or self.value(record, "Protected").lower() == "yes"
            or priority in ("required", "important")
        )

        depends = []
        for field in ("Pre-Depends", "Depends"):
            for entry in self.value(record, field).split(","):
                group = self._group(entry)
                if group and group not in depends:
                    depends.append(group)

        provides = []
        for entry in self.value(record, "Provides").split(","):
            relation = self._relation(entry)
            if relation and relation not in provides:
                provides.append(relation)

        optdepends = []
        for entry in self.value(record, "Recommends").split(","):
            relation = self._relation(entry)
            if relation and relation not in optdepends:
                optdepends.append(relation)

        return Package(
            name=name,
            version=self.value(record, "Version"),
            description=self.first(record, "Description"),
            size_bytes=_size_bytes(self.value(record, "Installed-Size")),
            manual=auto is None or (name, arch) not in auto,
            depends=depends,
            provides=provides,
            optdepends=optdepends,
            repository="dpkg",
            url=self.value(record, "Homepage"),
            groups=[self.value(record, "Section")] if self.value(record, "Section") else [],
            pinned=bool(status and status[0] == "hold"),
            essential=essential,
        )

    def _group(self, group: str) -> str:
        parts = []
        for alternative in split_alternatives(group):
            relation = self._relation(alternative)
            if relation:
                parts.append(relation)
        return " | ".join(parts)

    def _relation(self, entry: str) -> str:
        entry = ARCH_RESTRICTION_RE.sub("", entry).strip()
        if not entry or entry.startswith("$"):
            return ""

        name, op, version = parse_dep(entry)
        if not name:
            return ""

        name = name.split(":", 1)[0].strip()
        if not name:
            return ""
        if op and version:
            return f"{name} ({op} {version})"
        return name


class DpkgBackend(PackageBackend):
    id = "dpkg"
    title = "Debian / Ubuntu (dpkg)"
    source = "system"
    description = "Читает /var/lib/dpkg/status и /var/lib/apt/extended_states."

    def available(self) -> tuple[bool, str]:
        if not STATUS.is_file():
            return False, f"нет базы {STATUS}"
        if not os.access(STATUS, os.R_OK):
            return False, f"нет доступа к {STATUS}"
        return True, ""

    def load(self) -> Inventory:
        ok, reason = self.available()
        if not ok:
            raise BackendUnavailable(reason)

        try:
            text = STATUS.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            raise BackendUnavailable(f"{STATUS}: {exc}") from exc

        auto, auto_warning = self._auto_installed()
        packages, warnings = DpkgStatusParser().parse(
            text,
            auto=auto,
            native=self._native_arch(),
        )
        if not packages:
            raise BackendUnavailable("в базе dpkg нет установленных пакетов")
        if auto_warning:
            warnings.insert(0, auto_warning)

        return Inventory(
            packages=packages,
            backend=self.id,
            distro=read_os_release(),
            source=self.source,
            protected_roots=sorted(
                name for name, package in packages.items() if package.essential
            ),
            warnings=warnings,
            version_cmp=compare_debian_versions,
        )

    def _auto_installed(self) -> tuple[set[tuple[str, str]] | None, str]:
        if not EXTENDED_STATES.is_file():
            return None, f"нет {EXTENDED_STATES}: все пакеты считаются ручными"

        try:
            text = EXTENDED_STATES.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            return None, f"{EXTENDED_STATES}: {exc}; все пакеты считаются ручными"

        parser = DpkgStatusParser()
        auto = set()
        for record in parser.records(text):
            name = parser.value(record, "Package")
            if not name or parser.value(record, "Auto-Installed") != "1":
                continue
            arch = parser.value(record, "Architecture") or "all"
            auto.add((name, arch))
        return auto, ""

    def _native_arch(self) -> str:
        if shutil.which("dpkg"):
            try:
                result = subprocess.run(
                    ["dpkg", "--print-architecture"],
                    capture_output=True,
                    text=True,
                    timeout=5,
                    env={"LC_ALL": "C", "LANG": "C", "PATH": "/usr/bin:/bin"},
                    check=False,
                )
                if result.stdout.strip():
                    return result.stdout.strip()
            except (OSError, subprocess.TimeoutExpired):
                pass

        machine = platform.machine()
        return ARCH_ALIASES.get(machine, machine)


def _size_bytes(value: str) -> int:
    try:
        return int(value) * 1024
    except (TypeError, ValueError):
        return 0


def _unique(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))
