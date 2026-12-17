def test_health(client):
    response = client.get("/api/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["backend"]["id"] == "demo"
    assert payload["node_count"] == 9


def test_sources(client):
    response = client.get("/api/sources")

    assert response.status_code == 200
    ids = [source["id"] for source in response.json()["sources"]]
    assert "demo" in ids
    assert "pyalpm" in ids
    assert "dpkg" in ids
    assert "rpm" in ids


def test_full_graph(client):
    response = client.get("/api/graph")

    assert response.status_code == 200
    payload = response.json()
    assert payload["meta"]["node_count"] == 9
    assert payload["meta"]["link_count"] == 5
    assert payload["meta"]["orphan_count"] == 3
    assert payload["meta"]["safe_orphan_count"] == 2
    assert payload["meta"]["unused_count"] == 4
    assert payload["meta"]["unused_size_mb"] == 18.0
    assert len(payload["nodes"]) == 9
    assert len(payload["links"]) == 5


def test_graph_subgraph(client):
    response = client.get("/api/graph?root=app&depth=1&direction=deps")

    assert response.status_code == 200
    payload = response.json()
    assert payload["meta"]["node_count"] == 2
    assert payload["meta"]["link_count"] == 1
    assert {node["id"] for node in payload["nodes"]} == {"app", "libfoo"}


def test_graph_unknown_root(client):
    response = client.get("/api/graph?root=missing")
    assert response.status_code == 404


def test_package(client):
    response = client.get("/api/packages/app")

    assert response.status_code == 200
    payload = response.json()
    assert payload["type"] == "manual"
    assert payload["depends"][0]["spec"] == "libfoo"
    assert payload["why"] == ["app"]
    assert any("optlib" in item for item in payload["optdepends"])


def test_package_system(client):
    response = client.get("/api/packages/libc")

    assert response.status_code == 200
    payload = response.json()
    assert payload["type"] == "system"
    assert payload["protected"] is True
    assert payload["why"] == ["base", "libc"]
    assert "base" in payload["required_by"]


def test_package_unknown(client):
    response = client.get("/api/packages/missing")
    assert response.status_code == 404


def test_orphans(client):
    response = client.get("/api/orphans")

    assert response.status_code == 200
    payload = response.json()
    assert payload["direct_count"] == 3
    assert payload["safe_count"] == 2
    assert payload["optional_only_count"] == 1
    assert payload["unused_count"] == 4


def test_why(client):
    response = client.get("/api/why/libc")

    assert response.status_code == 200
    assert response.json() == {"package": "libc", "why": ["base", "libc"]}


def test_simulate_remove(client):
    response = client.post("/api/simulate-remove", json={"packages": ["app"]})

    assert response.status_code == 200
    payload = response.json()
    assert payload["will_remove_count"] == 2
    assert payload["cascade_count"] == 1
    assert payload["freed_mb"] == 70.0


def test_simulate_empty(client):
    response = client.post("/api/simulate-remove", json={"packages": []})
    assert response.status_code == 422
