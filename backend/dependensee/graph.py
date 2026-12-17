from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone

from .deps import parse_optdep
from .models import Inventory
from .resolver import Resolver


@dataclass
class GraphView:
    names: set[str]
    edges: list[tuple[str, str, str]]


class DependencyGraph:
    def __init__(self, inventory: Inventory):
        self.inventory = inventory
        self.packages = inventory.packages
        self.resolver = Resolver(self.packages, inventory.version_cmp)

        self.outgoing = {name: set() for name in self.packages}
        self.incoming = {name: set() for name in self.packages}
        self.optional_out = {name: set() for name in self.packages}
        self.optional_in = {name: set() for name in self.packages}
        self.edges: list[tuple[str, str, str]] = []
        self.edge_specs: dict[tuple[str, str], str] = {}
        self.unresolved: list[tuple[str, str]] = []

        self._build_edges()
        self.explicit = {name for name, package in self.packages.items() if package.manual}
        self.protected = self._protected_set()
        self.reachable = self._reachable(self.explicit | self.protected)
        self.direct_orphans = self._direct_orphans()
        # safe_orphans — как pacman -Qtdq: нет ни жёстких, ни опциональных зависимых.
        self.safe_orphans = {
            name for name in self.direct_orphans if not self.optional_in[name]
        }
        self.unused = self._unused()
        self.types = self._types()
        self.generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    def _build_edges(self):
        for name, package in self.packages.items():
            for group in package.depends:
                targets, _ = self.resolver.resolve_group(group)
                if not targets:
                    self.unresolved.append((name, group))
                    continue

                for target in targets:
                    if target.name == name:
                        continue
                    self.outgoing[name].add(target.name)
                    self.incoming[target.name].add(name)
                    key = (name, target.name)
                    if key not in self.edge_specs:
                        self.edge_specs[key] = group
                        self.edges.append((name, target.name, group))

            for entry in package.optdepends:
                spec = parse_optdep(entry)
                if not spec:
                    continue
                for target in self.resolver.satisfiers(spec):
                    if target.name == name:
                        continue
                    self.optional_out[name].add(target.name)
                    self.optional_in[target.name].add(name)

    def _reachable(self, roots: set[str], allowed: set[str] | None = None) -> set[str]:
        seen = set()
        queue = deque()

        for name in roots:
            if name not in self.packages:
                continue
            if allowed is not None and name not in allowed:
                continue
            if name not in seen:
                seen.add(name)
                queue.append(name)

        while queue:
            current = queue.popleft()
            for target in self.outgoing.get(current, ()):
                if target in seen:
                    continue
                if allowed is not None and target not in allowed:
                    continue
                seen.add(target)
                queue.append(target)

        return seen

    def _protected_set(self) -> set[str]:
        roots = {name for name in self.inventory.protected_roots if name in self.packages}
        return roots | self._reachable(roots)

    def _direct_orphans(self) -> set[str]:
        return {
            name
            for name, package in self.packages.items()
            if not package.manual
            and not package.pinned
            and not package.essential
            and not self.incoming[name]
            and name not in self.protected
        }

    def _unused(self) -> set[str]:
        return {
            name
            for name, package in self.packages.items()
            if not package.manual
            and not package.pinned
            and not package.essential
            and name not in self.reachable
            and name not in self.protected
        }

    def _types(self) -> dict[str, str]:
        result = {}
        for name, package in self.packages.items():
            if name in self.protected:
                result[name] = "system"
            elif package.manual:
                result[name] = "manual"
            elif name in self.direct_orphans:
                result[name] = "orphan"
            else:
                result[name] = "dependency"
        return result

    def subgraph(self, root: str, depth: int = 2, direction: str = "both") -> GraphView:
        if root not in self.packages:
            raise KeyError(root)

        depth = max(1, min(depth, 10))
        if direction not in ("deps", "rdeps", "both"):
            direction = "both"

        names = {root}
        frontier = {root}
        for _ in range(depth):
            next_frontier = set()
            for name in frontier:
                if direction in ("deps", "both"):
                    next_frontier.update(self.outgoing[name])
                if direction in ("rdeps", "both"):
                    next_frontier.update(self.incoming[name])
            next_frontier -= names
            if not next_frontier:
                break
            names |= next_frontier
            frontier = next_frontier

        edges = [
            (source, target, spec)
            for (source, target), spec in self.edge_specs.items()
            if source in names and target in names
        ]
        return GraphView(names=names, edges=edges)

    def why(self, name: str) -> list[str]:
        roots = self.explicit | {
            root for root in self.inventory.protected_roots if root in self.packages
        }
        if name in roots:
            return [name]

        queue = deque([(name, [name])])
        seen = {name}
        while queue:
            current, path = queue.popleft()
            for parent in sorted(self.incoming.get(current, ())):
                if parent in seen:
                    continue
                next_path = path + [parent]
                if parent in roots:
                    return list(reversed(next_path))
                seen.add(parent)
                queue.append((parent, next_path))
        return []

    def simulate_remove(
        self,
        targets: list[str],
        include_existing_unused: bool = False,
        cascade: bool = True,
    ) -> dict:
        unknown = sorted(set(targets) - set(self.packages))
        blocked = sorted(set(targets) & self.protected)
        requested = [
            name
            for name in dict.fromkeys(targets)
            if name in self.packages and name not in self.protected
        ]

        removed = set(requested)
        if include_existing_unused:
            removed |= self.unused

        if cascade and removed:
            keep_roots = (self.explicit | self.protected) - removed
            kept = set(self.packages) - removed
            after = self._reachable(keep_roots, allowed=kept)
            became_unused = (self.reachable - after) - removed
            became_unused = {
                name
                for name in became_unused
                if name in kept
                and not self.packages[name].manual
                and not self.packages[name].pinned
                and not self.packages[name].essential
            }
            became_unused -= self.protected
            removed |= became_unused

        kept_after = set(self.packages) - removed
        broken = []
        for name in sorted(kept_after):
            package = self.packages[name]
            missing = [
                group
                for group in package.depends
                if self.resolver.group_satisfied(group)
                and not self.resolver.group_satisfied(group, kept_after)
            ]
            if missing:
                broken.append(
                    {
                        "id": name,
                        "type": self.types.get(name, "dependency"),
                        "missing": missing,
                    }
                )

        def ref(name: str) -> dict:
            package = self.packages[name]
            return {
                "id": name,
                "label": name,
                "version": package.version,
                "size_mb": package.size_mb,
                "description": package.description,
                "repository": package.repository,
                "type": self.types.get(name, "dependency"),
            }

        cascade_names = sorted(removed - set(requested))
        ordered = list(dict.fromkeys(requested)) + cascade_names
        freed_bytes = sum(self.packages[name].size_bytes for name in removed)

        notes = []
        if blocked:
            notes.append("Защищённые пакеты пропущены: " + ", ".join(blocked))
        if self.unused and not include_existing_unused:
            notes.append(
                f"В системе уже есть {len(self.unused)} неиспользуемых пакетов; "
                "они не входят в каскад этого удаления."
            )
        if unknown:
            notes.append("Не найдены пакеты: " + ", ".join(unknown))

        return {
            "requested": requested,
            "blocked": blocked,
            "unknown": unknown,
            "will_remove": [ref(name) for name in ordered],
            "will_remove_count": len(ordered),
            "cascade": [ref(name) for name in cascade_names],
            "cascade_count": len(cascade_names),
            "broken": broken,
            "freed_mb": round(freed_bytes / 1024 / 1024, 2),
            "include_existing_unused": include_existing_unused,
            "notes": notes,
        }
