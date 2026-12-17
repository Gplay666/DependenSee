from .deps import compare_versions, parse_dep, split_alternatives
from .models import Package


class Resolver:
    def __init__(self, packages: dict[str, Package], version_cmp=None):
        self.packages = packages
        self.version_cmp = version_cmp or compare_versions
        self.providers: dict[str, list[Package]] = {}

        for package in packages.values():
            for entry in package.provides:
                name, _, _ = parse_dep(entry)
                if name:
                    self.providers.setdefault(name, []).append(package)

    def version_ok(self, version: str, op: str, wanted: str) -> bool:
        if not op:
            return True
        if not version:
            return False

        result = self.version_cmp(version, wanted)
        if op in ("=", "=="):
            return result == 0
        if op == ">=":
            return result >= 0
        if op == "<=":
            return result <= 0
        if op in (">", ">>"):
            return result > 0
        if op in ("<", "<<"):
            return result < 0
        if op == "!=":
            return result != 0
        return False

    def provide_ok(self, package: Package, name: str, op: str, wanted: str) -> bool:
        for entry in package.provides:
            provided_name, provided_op, provided_version = parse_dep(entry)
            if provided_name != name:
                continue
            if not op:
                return True
            if provided_op and self.version_ok(provided_version, op, wanted):
                return True
        return False

    def matches(self, package: Package, name: str, op: str, wanted: str) -> bool:
        if package.name == name and self.version_ok(package.version, op, wanted):
            return True
        return self.provide_ok(package, name, op, wanted)

    def satisfiers(self, spec: str, available: set[str] | None = None) -> list[Package]:
        name, op, wanted = parse_dep(spec)
        if not name:
            return []

        candidates = []
        if name in self.packages:
            candidates.append(self.packages[name])
        candidates.extend(self.providers.get(name, []))

        found = []
        seen = set()
        for package in candidates:
            if package.name in seen:
                continue
            if available is not None and package.name not in available:
                continue
            if self.matches(package, name, op, wanted):
                seen.add(package.name)
                found.append(package)

        found.sort(key=lambda package: (package.name != name, package.name))
        return found

    def resolve_group(
        self, group: str, available: set[str] | None = None
    ) -> tuple[list[Package], str]:
        for alternative in split_alternatives(group):
            found = self.satisfiers(alternative, available)
            if found:
                return found, alternative
        return [], ""

    def group_satisfied(self, group: str, available: set[str] | None = None) -> bool:
        found, _ = self.resolve_group(group, available)
        return bool(found)
