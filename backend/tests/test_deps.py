import pytest

from dependensee.deps import parse_dep, parse_optdep, split_alternatives


@pytest.mark.parametrize(
    "spec, expected",
    [
        ("foo", ("foo", "", "")),
        ("7zip", ("7zip", "", "")),
        ("foo>=1.2", ("foo", ">=", "1.2")),
        ("foo<=1.2", ("foo", "<=", "1.2")),
        ("foo=1.2", ("foo", "=", "1.2")),
        ("foo!=1.2", ("foo", "!=", "1.2")),
        ("libfoo.so=1-64", ("libfoo.so", "=", "1-64")),
        ("foo (>= 1.2)", ("foo", ">=", "1.2")),
        ("foo (<< 2.0)", ("foo", "<<", "2.0")),
        ("foo: описание", ("foo", "", "")),
        ("pkgconfig(foo)", ("pkgconfig(foo)", "", "")),
        ("libc.so.6()(64bit)", ("libc.so.6()(64bit)", "", "")),
        ("pkgconfig(foo) >= 1.2", ("pkgconfig(foo)", ">=", "1.2")),
    ],
)
def test_parse_dep(spec, expected):
    assert parse_dep(spec) == expected


def test_parse_optdep():
    assert parse_optdep("bash-completion: for tab completion [installed]") == "bash-completion"
    assert parse_optdep("foo>=1.2: extra [installed]") == "foo"


def test_split_alternatives():
    assert split_alternatives("a | b | c") == ["a", "b", "c"]
    assert split_alternatives("a") == ["a"]
