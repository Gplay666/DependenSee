def test_demo_graph_sets(demo_graph):
    assert len(demo_graph.packages) == 9
    assert len(demo_graph.edges) == 5

    assert demo_graph.protected == {"base", "libc"}
    assert demo_graph.reachable == {"base", "libc", "app", "libfoo"}
    assert demo_graph.direct_orphans == {"orphan", "safe", "optlib"}
    assert demo_graph.safe_orphans == {"orphan", "safe"}
    assert demo_graph.unused == {"orphan", "safe", "optlib", "tail"}


def test_demo_graph_types(demo_graph):
    assert demo_graph.types == {
        "base": "system",
        "libc": "system",
        "libfoo": "dependency",
        "app": "manual",
        "orphan": "orphan",
        "tail": "dependency",
        "safe": "orphan",
        "optlib": "orphan",
        "pinned": "dependency",
    }


def test_demo_edges(demo_graph):
    assert set(demo_graph.edges) == {
        ("base", "libc", "libc"),
        ("app", "libfoo", "libfoo"),
        ("libfoo", "libc", "libc"),
        ("orphan", "tail", "tail"),
        ("tail", "libc", "libc"),
    }


def test_optional_links(demo_graph):
    assert demo_graph.optional_out["app"] == {"optlib"}
    assert demo_graph.optional_in["optlib"] == {"app"}


def test_why(demo_graph):
    assert demo_graph.why("app") == ["app"]
    assert demo_graph.why("libc") == ["base", "libc"]
    assert demo_graph.why("optlib") == []


def test_subgraph(demo_graph):
    view = demo_graph.subgraph("app", depth=1, direction="deps")
    assert view.names == {"app", "libfoo"}
    assert view.edges == [("app", "libfoo", "libfoo")]

    view = demo_graph.subgraph("libc", depth=1, direction="rdeps")
    assert view.names == {"libc", "base", "libfoo", "tail"}
    assert {edge[:2] for edge in view.edges} == {
        ("base", "libc"),
        ("libfoo", "libc"),
        ("tail", "libc"),
    }
