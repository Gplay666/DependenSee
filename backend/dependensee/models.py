from dataclasses import dataclass, field
from typing import Callable


@dataclass
class Package:
    name: str
    version: str = ""
    description: str = ""
    size_bytes: int = 0
    manual: bool = False
    depends: list[str] = field(default_factory=list)
    provides: list[str] = field(default_factory=list)
    optdepends: list[str] = field(default_factory=list)
    repository: str = ""
    url: str = ""
    licenses: list[str] = field(default_factory=list)
    groups: list[str] = field(default_factory=list)
    pinned: bool = False
    essential: bool = False

    @property
    def size_mb(self) -> float:
        return round(self.size_bytes / 1024 / 1024, 2)


@dataclass
class Inventory:
    packages: dict[str, Package]
    backend: str
    distro: str = ""
    source: str = "system"
    protected_roots: list[str] = field(default_factory=lambda: ["base"])
    warnings: list[str] = field(default_factory=list)
    version_cmp: Callable[[str, str], int] | None = None
