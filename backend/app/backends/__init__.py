from .base import BackendUnavailable, PackageBackend
from .demo import DemoBackend
from .dpkg_backend import DpkgBackend
from .pacman_cli import PacmanCliBackend
from .pyalpm_backend import PyAlpmBackend
from .rpm_backend import RpmBackend

SYSTEM_BACKENDS = [
    PyAlpmBackend(),
    PacmanCliBackend(),
    DpkgBackend(),
    RpmBackend(),
]
ALL_BACKENDS = SYSTEM_BACKENDS + [DemoBackend()]


def get_backend(source: str) -> PackageBackend:
    source = (source or "system").strip()

    if source in ("system", "auto"):
        for backend in SYSTEM_BACKENDS:
            available, _ = backend.available()
            if available:
                return backend
        raise BackendUnavailable("нет доступного системного бэкенда")

    for backend in ALL_BACKENDS:
        if backend.id == source:
            available, reason = backend.available()
            if not available:
                raise BackendUnavailable(f"{backend.title}: {reason}")
            return backend

    raise BackendUnavailable(f"неизвестный источник: {source}")


def list_sources() -> list[dict]:
    return [backend.info() for backend in ALL_BACKENDS]
