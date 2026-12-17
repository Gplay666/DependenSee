import platform
from abc import ABC, abstractmethod
from pathlib import Path

from ..models import Inventory


class BackendUnavailable(RuntimeError):
    pass


def read_os_release() -> str:
    path = Path("/etc/os-release")
    if not path.is_file():
        return platform.platform()

    values = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if "=" not in line or line.lstrip().startswith("#"):
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")

    return values.get("PRETTY_NAME") or values.get("NAME") or platform.platform()


class PackageBackend(ABC):
    id = "base"
    title = "Base"
    source = "system"
    description = ""

    @abstractmethod
    def available(self) -> tuple[bool, str]:
        raise NotImplementedError

    @abstractmethod
    def load(self) -> Inventory:
        raise NotImplementedError

    def info(self) -> dict:
        available, reason = self.available()
        return {
            "id": self.id,
            "title": self.title,
            "source": self.source,
            "description": self.description,
            "available": available,
            "reason": reason,
        }
