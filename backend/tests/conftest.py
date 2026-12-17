import pytest
from fastapi.testclient import TestClient

from dependensee.backends.demo import DemoBackend
from dependensee.graph import DependencyGraph
from dependensee.main import create_app
from dependensee.models import Inventory, Package
from dependensee.service import SnapshotService


@pytest.fixture
def demo_graph():
    return DependencyGraph(DemoBackend().load())


@pytest.fixture
def client():
    service = SnapshotService(default_source="demo")
    app = create_app(service=service, mount_frontend=False)
    return TestClient(app)


@pytest.fixture
def inventory_factory():
    def make(packages, protected=None):
        return Inventory(
            packages={package.name: package for package in packages},
            backend="test",
            distro="Test Linux",
            source="test",
            protected_roots=protected or [],
        )

    return make


@pytest.fixture
def provider_graph(inventory_factory):
    packages = [
        Package("base", version="1", manual=True, size_bytes=1_000_000),
        Package("app", version="1", manual=True, depends=["virt"], size_bytes=10_000_000),
        Package("p1", version="1", provides=["virt=1"], size_bytes=2_000_000),
        Package("p2", version="1", provides=["virt=1"], size_bytes=3_000_000),
    ]
    return DependencyGraph(inventory_factory(packages, protected=["base"]))
