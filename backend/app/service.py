import threading
import time
from dataclasses import dataclass

from .backends import BackendUnavailable, get_backend, list_sources
from .deps import split_alternatives
from .graph import DependencyGraph, GraphView


@dataclass
class CacheEntry:
    graph: DependencyGraph
    stored_at: float


class SnapshotService:
    def __init__(self, default_source: str = "system", ttl: float = 15):
        self.default_source = default_source
        self.ttl = ttl
        self.cache: dict[str, CacheEntry] = {}
        self.lock = threading.Lock()

    def snapshot(self, source: str | None = None, refresh: bool = False):
        source = source or self.default_source
        backend = get_backend(source)

        with self.lock:
            entry = self.cache.get(backend.id)
            if entry and not refresh and time.time() - entry.stored_at < self.ttl:
                return backend, entry.graph

            inventory = backend.load()
            graph = DependencyGraph(inventory)
            self.cache[backend.id] = CacheEntry(graph=graph, stored_at=time.time())
            return backend, graph

    def graph_payload(self, graph: DependencyGraph, view: GraphView | None = None) -> dict:
        names = view.names if view else set(graph.packages)
        edges = view.edges if view else graph.edges

        nodes = []
        for name in sorted(names):
            package = graph.packages[name]
            nodes.append(
                {
                    "id": name,
                    "label": name,
                    "type": graph.types.get(name, "dependency"),
                    "size_mb": package.size_mb,
                    "description": package.description or f"{name} {package.version}".strip(),
                    "version": package.version,
                    "reason": "manual" if package.manual else "dependency",
                    "repository": package.repository,
                    "source": graph.inventory.source,
                    "protected": name in graph.protected,
                    "pinned": package.pinned,
                    "direct_orphan": name in graph.direct_orphans,
                    "safe_orphan": name in graph.safe_orphans,
                    "unused": name in graph.unused,
                    "optional_for_count": len(graph.optional_in[name]),
                    "dependency_count": len(graph.outgoing[name]),
                    "dependent_count": len(graph.incoming[name]),
                }
            )

        links = [
            {"source": source, "target": target, "spec": spec}
            for source, target, spec in edges
            if source in names and target in names
        ]
        links.sort(key=lambda link: (link["source"], link["target"]))

        counts = {"manual": 0, "dependency": 0, "orphan": 0, "system": 0}
        for name in names:
            counts[graph.types.get(name, "dependency")] += 1

        unused_names = {name for name in graph.unused if name in names}
        unused_size = sum(graph.packages[name].size_bytes for name in unused_names)
        warnings = list(graph.inventory.warnings)
        if graph.unresolved:
            package, spec = graph.unresolved[0]
            warnings.append(
                f"не разрешено зависимостей: {len(graph.unresolved)} "
                f"(например, {package} -> {spec})"
            )

        meta = {
            "name": graph.inventory.distro or "Linux",
            "description": (
                f"{len(nodes)} пакетов, {len(links)} связей; "
                f"источник: {graph.inventory.backend}"
            ),
            "backend": graph.inventory.backend,
            "source": graph.inventory.source,
            "generated_at": graph.generated_at,
            "node_count": len(nodes),
            "link_count": len(links),
            "manual_count": counts["manual"],
            "dependency_count": counts["dependency"],
            "orphan_count": counts["orphan"],
            "system_count": counts["system"],
            "explicit_count": sum(
                1 for name in names if graph.packages[name].manual
            ),
            "protected_count": sum(1 for name in names if name in graph.protected),
            "safe_orphan_count": sum(
                1 for name in names if name in graph.safe_orphans
            ),
            "optional_only_count": sum(
                1
                for name in names
                if name in graph.direct_orphans and name not in graph.safe_orphans
            ),
            "unused_count": len(unused_names),
            "unused_size_mb": round(unused_size / 1024 / 1024, 2),
            "pinned_count": sum(
                1 for name in names if graph.packages[name].pinned
            ),
            "unresolved_count": len(graph.unresolved),
            "warnings": warnings,
        }
        return {"meta": meta, "nodes": nodes, "links": links}

    def package_payload(self, graph: DependencyGraph, name: str) -> dict | None:
        package = graph.packages.get(name)
        if package is None:
            return None

        depends = []
        for group in package.depends:
            alternatives = []
            for alternative in split_alternatives(group):
                found = graph.resolver.satisfiers(alternative)
                alternatives.append(
                    {
                        "spec": alternative,
                        "installed": [candidate.name for candidate in found],
                    }
                )
            depends.append({"spec": group, "alternatives": alternatives})

        return {
            "id": name,
            "label": name,
            "type": graph.types.get(name, "dependency"),
            "version": package.version,
            "description": package.description,
            "size_mb": package.size_mb,
            "size_bytes": package.size_bytes,
            "reason": "manual" if package.manual else "dependency",
            "repository": package.repository,
            "url": package.url,
            "licenses": package.licenses,
            "groups": package.groups,
            "protected": name in graph.protected,
            "pinned": package.pinned,
            "direct_orphan": name in graph.direct_orphans,
            "safe_orphan": name in graph.safe_orphans,
            "unused": name in graph.unused,
            "depends": depends,
            "optdepends": package.optdepends,
            "provides": package.provides,
            "required_by": sorted(graph.incoming[name]),
            "optional_for": sorted(graph.optional_in[name]),
            "why": graph.why(name),
        }

    def orphans_payload(self, graph: DependencyGraph) -> dict:
        def ref(name: str) -> dict:
            package = graph.packages[name]
            return {
                "id": name,
                "label": name,
                "version": package.version,
                "size_mb": package.size_mb,
                "description": package.description,
                "repository": package.repository,
                "type": graph.types.get(name, "dependency"),
                "optional_for": sorted(graph.optional_in[name]),
            }

        direct = sorted(graph.direct_orphans)
        safe = sorted(graph.safe_orphans)
        optional_only = sorted(graph.direct_orphans - graph.safe_orphans)
        unused = sorted(graph.unused)

        def total(names: list[str]) -> float:
            return round(
                sum(graph.packages[name].size_bytes for name in names) / 1024 / 1024,
                2,
            )

        return {
            "direct": [ref(name) for name in direct],
            "direct_count": len(direct),
            "direct_size_mb": total(direct),
            "safe": [ref(name) for name in safe],
            "safe_count": len(safe),
            "safe_size_mb": total(safe),
            "optional_only": [ref(name) for name in optional_only],
            "optional_only_count": len(optional_only),
            "optional_only_size_mb": total(optional_only),
            "unused": [ref(name) for name in unused],
            "unused_count": len(unused),
            "unused_size_mb": total(unused),
            "notes": [
                "direct: автоматические пакеты без жёстких входящих зависимостей.",
                "safe: direct без опциональных зависимых (аналог pacman -Qtdq).",
                "unused: полный каскад, недостижимый от manual/protected.",
            ],
        }

    def simulation_payload(
        self,
        source: str | None = None,
        packages: list[str] | None = None,
        include_existing_unused: bool = False,
        cascade: bool = True,
        refresh: bool = False,
    ) -> dict:
        _, graph = self.snapshot(source, refresh=refresh)
        result = graph.simulate_remove(
            packages or [],
            include_existing_unused=include_existing_unused,
            cascade=cascade,
        )
        result["backend"] = graph.inventory.backend
        result["source"] = graph.inventory.source
        result["generated_at"] = graph.generated_at
        return result

    def health_payload(self, source: str | None = None) -> dict:
        try:
            backend, graph = self.snapshot(source)
        except BackendUnavailable as exc:
            return {
                "status": "unavailable",
                "error": str(exc),
                "sources": list_sources(),
            }

        return {
            "status": "ok",
            "backend": backend.info(),
            "sources": list_sources(),
            "cache_ttl_seconds": self.ttl,
            "node_count": len(graph.packages),
            "link_count": len(graph.edges),
            "generated_at": graph.generated_at,
        }
