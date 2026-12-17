def ids(items):
    return [item["id"] for item in items]


def test_remove_app_with_cascade(demo_graph):
    result = demo_graph.simulate_remove(["app"])

    assert result["requested"] == ["app"]
    assert ids(result["will_remove"]) == ["app", "libfoo"]
    assert ids(result["cascade"]) == ["libfoo"]
    assert result["broken"] == []
    assert result["freed_mb"] == 70.0
    assert any("4" in note for note in result["notes"])


def test_remove_direct_orphan_does_not_touch_other_unused(demo_graph):
    result = demo_graph.simulate_remove(["orphan"])

    assert ids(result["will_remove"]) == ["orphan"]
    assert result["freed_mb"] == 10.0
    assert "tail" not in ids(result["will_remove"])
    assert "safe" not in ids(result["will_remove"])
    assert "optlib" not in ids(result["will_remove"])


def test_remove_breaks_manual_package(demo_graph):
    result = demo_graph.simulate_remove(["libfoo"])

    assert ids(result["will_remove"]) == ["libfoo"]
    assert result["cascade"] == []
    assert result["broken"] == [
        {"id": "app", "type": "manual", "missing": ["libfoo"]}
    ]


def test_protected_package_is_blocked(demo_graph):
    result = demo_graph.simulate_remove(["libc"])

    assert result["requested"] == []
    assert result["blocked"] == ["libc"]
    assert result["will_remove_count"] == 0


def test_unknown_package(demo_graph):
    result = demo_graph.simulate_remove(["nope"])

    assert result["unknown"] == ["nope"]
    assert result["will_remove_count"] == 0


def test_include_existing_unused(demo_graph):
    result = demo_graph.simulate_remove(["app"], include_existing_unused=True)

    assert set(ids(result["will_remove"])) == {
        "app",
        "libfoo",
        "orphan",
        "tail",
        "safe",
        "optlib",
    }
    assert "pinned" not in ids(result["will_remove"])
    assert result["broken"] == []


def test_without_cascade(demo_graph):
    result = demo_graph.simulate_remove(["app"], cascade=False)

    assert ids(result["will_remove"]) == ["app"]
    assert result["cascade"] == []


def test_alternative_provider_keeps_dependency(provider_graph):
    result = provider_graph.simulate_remove(["p1"])

    assert result["broken"] == []
    assert result["cascade"] == []
    assert ids(result["will_remove"]) == ["p1"]


def test_removing_all_providers_breaks_dependency(provider_graph):
    result = provider_graph.simulate_remove(["p1", "p2"])

    assert result["broken"] == [
        {"id": "app", "type": "manual", "missing": ["virt"]}
    ]


def test_removing_app_cascades_providers(provider_graph):
    result = provider_graph.simulate_remove(["app"])

    assert set(ids(result["will_remove"])) == {"app", "p1", "p2"}
    assert set(ids(result["cascade"])) == {"p1", "p2"}
