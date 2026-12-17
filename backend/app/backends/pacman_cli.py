import re
import shutil
import subprocess
from pathlib import Path

from ..models import Inventory, Package
from .base import BackendUnavailable, PackageBackend, read_os_release

LOCAL_DB = Path("/var/lib/pacman/local")
SIZE_UNITS = {"B": 1, "KiB": 1024, "MiB": 1024 ** 2, "GiB": 1024 ** 3, "TiB": 1024 ** 4}
SIZE_RE = re.compile(r"^([0-9]+(?:\.[0-9]+)?)\s+(B|KiB|MiB|GiB|TiB)$")
NONE_VALUES = {"", "none", "нет"}


class PacmanInfoParser:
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
                    current[key].append(line.strip())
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

    def words(self, record: dict[str, list[str]], key: str) -> list[str]:
        value = self.value(record, key)
        if value.lower() in NONE_VALUES:
            return []
        return [part for part in value.split() if part.lower() not in NONE_VALUES]

    def lines(self, record: dict[str, list[str]], key: str) -> list[str]:
        values = record.get(key, [])
        if len(values) == 1 and values[0].strip().lower() in NONE_VALUES:
            return []
        return [line.strip() for line in values if line.strip()]

    def parse_size(self, value: str) -> int:
        match = SIZE_RE.match(value.strip())
        if not match:
            return 0
        return int(float(match.group(1)) * SIZE_UNITS[match.group(2)])

    def parse(self, text: str) -> dict[str, Package]:
        packages = {}
        for record in self.records(text):
            name = self.value(record, "Name")
            if not name:
                continue

            reason = self.value(record, "Install Reason").lower()
            packages[name] = Package(
                name=name,
                version=self.value(record, "Version"),
                description=self.value(record, "Description"),
                size_bytes=self.parse_size(self.value(record, "Installed Size")),
                manual="explicitly" in reason,
                depends=self.words(record, "Depends On"),
                provides=self.words(record, "Provides"),
                optdepends=self.lines(record, "Optional Deps"),
                repository=self.value(record, "Installed From") or "local",
                url=self.value(record, "URL"),
                licenses=self.words(record, "Licenses"),
                groups=self.words(record, "Groups"),
            )
        return packages


class PacmanCliBackend(PackageBackend):
    id = "pacman-cli"
    title = "Arch Linux (pacman -Qi)"
    source = "system"
    description = "Резервный разбор pacman -Qi без pyalpm."

    def available(self) -> tuple[bool, str]:
        if shutil.which("pacman") is None:
            return False, "pacman не найден"
        if not LOCAL_DB.is_dir():
            return False, f"нет базы {LOCAL_DB}"
        return True, ""

    def load(self) -> Inventory:
        ok, reason = self.available()
        if not ok:
            raise BackendUnavailable(reason)

        env = {"LC_ALL": "C", "LANG": "C", "PATH": "/usr/bin:/bin"}
        try:
            result = subprocess.run(
                ["pacman", "-Qi"],
                capture_output=True,
                text=True,
                timeout=60,
                env=env,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise BackendUnavailable(f"pacman -Qi: {exc}") from exc

        if not result.stdout.strip():
            raise BackendUnavailable(result.stderr.strip() or "pacman -Qi не вернул данные")

        packages = PacmanInfoParser().parse(result.stdout)
        return Inventory(
            packages=packages,
            backend=self.id,
            distro=read_os_release(),
            source=self.source,
            protected_roots=["base"],
            warnings=[],
        )
