from dependensee.models import Package
from dependensee.resolver import Resolver


def make_resolver(packages):
    return Resolver({package.name: package for package in packages})


def test_exact_name_and_version():
    resolver = make_resolver([Package("foo", version="1.5")])

    assert [p.name for p in resolver.satisfiers("foo")] == ["foo"]
    assert [p.name for p in resolver.satisfiers("foo>=1.2")] == ["foo"]
    assert resolver.satisfiers("foo>=2.0") == []


def test_versioned_provide():
    resolver = make_resolver(
        [
            Package("libbpf", version="1", provides=["libbpf.so=1-64"]),
            Package("lib32-libbpf", version="1", provides=["libbpf.so=1-32"]),
        ]
    )

    found = resolver.satisfiers("libbpf.so=1-64")
    assert [p.name for p in found] == ["libbpf"]


def test_unversioned_provide_does_not_match_versioned_dependency():
    resolver = make_resolver([Package("foo", provides=["bar"])])

    assert [p.name for p in resolver.satisfiers("bar")] == ["foo"]
    assert resolver.satisfiers("bar>=1") == []


def test_or_group_and_alternative_order():
    resolver = make_resolver(
        [
            Package("a", version="1"),
            Package("b", version="1"),
        ]
    )

    found, alternative = resolver.resolve_group("a | b")
    assert alternative == "a"
    assert [p.name for p in found] == ["a"]

    resolver = make_resolver([Package("b", version="1")])
    found, alternative = resolver.resolve_group("a | b")
    assert alternative == "b"
    assert [p.name for p in found] == ["b"]


def test_available_filter():
    resolver = make_resolver([Package("foo", version="1")])

    assert resolver.satisfiers("foo") != []
    assert resolver.satisfiers("foo", available=set()) == []
    assert not resolver.group_satisfied("foo", available={"bar"})


def test_exact_name_goes_before_provider():
    resolver = make_resolver(
        [
            Package("virt", version="1"),
            Package("provider", version="1", provides=["virt=1"]),
        ]
    )

    assert [p.name for p in resolver.satisfiers("virt")] == ["virt", "provider"]


def test_rpm_capability_provides():
    resolver = make_resolver(
        [
            Package("libfoo", version="1.5", provides=["pkgconfig(foo) = 1.5"]),
            Package("glibc", version="2.38", provides=["libc.so.6()(64bit)"]),
        ]
    )

    assert [p.name for p in resolver.satisfiers("pkgconfig(foo) >= 1.0")] == ["libfoo"]
    assert [p.name for p in resolver.satisfiers("libc.so.6()(64bit)")] == ["glibc"]
