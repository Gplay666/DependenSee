import os
import sys
import sysconfig
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .backends import list_sources
from .backends.base import BackendUnavailable
from .service import SnapshotService


def frontend_directory() -> Path | None:
    candidates = []
    override = os.environ.get("DEPENDENSE_FRONTEND")
    if override:
        candidates.append(Path(override).expanduser())

    package_dir = Path(__file__).resolve().parent
    candidates.append(package_dir / "static")
    candidates.append(Path(__file__).resolve().parents[2] / "frontend")
    candidates.append(Path(sys.prefix) / "share" / "dependensee" / "frontend")
    candidates.append(Path(sys.base_prefix) / "share" / "dependensee" / "frontend")
    candidates.append(Path(sysconfig.get_path("data")) / "share" / "dependensee" / "frontend")

    for candidate in candidates:
        if (candidate / "index.html").is_file():
            return candidate.resolve()
    return None


FRONTEND = frontend_directory()


def cors_origins() -> list[str]:
    raw = os.environ.get(
        "DEPENDENSE_CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:8000,http://127.0.0.1:8000,"
        "http://localhost:8080,http://127.0.0.1:8080",
    )
    return [item.strip() for item in raw.split(",") if item.strip()]


class RemoveRequest(BaseModel):
    packages: list[str]
    source: str | None = None
    include_existing_unused: bool = False
    cascade: bool = True
    refresh: bool = False


def create_app(service: SnapshotService | None = None, mount_frontend: bool = True) -> FastAPI:
    service = service or SnapshotService()

    app = FastAPI(
        title="DependenSee API",
        version="0.1.0",
        description="Граф зависимостей пакетов, сироты и симуляция удаления.",
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )

    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins(),
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    def snapshot(source: str | None, refresh: bool = False):
        try:
            return service.snapshot(source, refresh=refresh)
        except BackendUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/health")
    def health(source: str | None = None):
        return service.health_payload(source)

    @app.get("/api/sources")
    def sources():
        return {"sources": list_sources()}

    @app.get("/api/graph")
    def graph(
        source: str | None = None,
        root: str | None = None,
        depth: int = Query(2, ge=1, le=10),
        direction: str = Query("both", pattern="^(deps|rdeps|both)$"),
        refresh: bool = False,
    ):
        _, dependency_graph = snapshot(source, refresh)
        view = None

        if root:
            if root not in dependency_graph.packages:
                raise HTTPException(status_code=404, detail=f"пакет не найден: {root}")
            view = dependency_graph.subgraph(root, depth=depth, direction=direction)

        return service.graph_payload(dependency_graph, view)

    @app.get("/api/packages/{name:path}")
    def package(name: str, source: str | None = None, refresh: bool = False):
        _, dependency_graph = snapshot(source, refresh)
        payload = service.package_payload(dependency_graph, name)
        if payload is None:
            raise HTTPException(status_code=404, detail=f"пакет не найден: {name}")
        return payload

    @app.get("/api/why/{name:path}")
    def why(name: str, source: str | None = None, refresh: bool = False):
        _, dependency_graph = snapshot(source, refresh)
        if name not in dependency_graph.packages:
            raise HTTPException(status_code=404, detail=f"пакет не найден: {name}")
        return {"package": name, "why": dependency_graph.why(name)}

    @app.get("/api/orphans")
    def orphans(source: str | None = None, refresh: bool = False):
        _, dependency_graph = snapshot(source, refresh)
        return service.orphans_payload(dependency_graph)

    @app.post("/api/simulate-remove")
    def simulate_remove(request: RemoveRequest):
        packages = [name.strip() for name in request.packages if name.strip()]
        if not packages:
            raise HTTPException(status_code=422, detail="список пакетов пуст")

        try:
            return service.simulation_payload(
                source=request.source,
                packages=packages,
                include_existing_unused=request.include_existing_unused,
                cascade=request.cascade,
                refresh=request.refresh,
            )
        except BackendUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    if mount_frontend and FRONTEND is not None and FRONTEND.is_dir():
        app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
    else:

        @app.get("/")
        def index():
            return {
                "name": "DependenSee API",
                "docs": "/api/docs",
                "frontend": "не найден каталог frontend/",
            }

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "dependensee.main:app",
        host=os.environ.get("DEPENDENSE_HOST", "127.0.0.1"),
        port=int(os.environ.get("DEPENDENSE_PORT", "8000")),
        reload=False,
    )
