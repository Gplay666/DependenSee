import pytest

from dependensee.versions import compare_debian_versions, compare_rpm_versions


@pytest.mark.parametrize(
    "left, right",
    [
        ("1.0~rc1", "1.0"),
        ("1.0", "1.0-1"),
        ("1.0-1", "1.0-2"),
        ("1.0", "1:0.9"),
        ("2.0", "10.0"),
        ("1.0a", "1.0b"),
        ("1.0", "1.0+git"),
        ("1.0-1~bpo1", "1.0-1"),
    ],
)
def test_debian_versions_order(left, right):
    assert compare_debian_versions(left, right) < 0
    assert compare_debian_versions(right, left) > 0


def test_debian_versions_equal():
    assert compare_debian_versions("1.0", "1.0-0") == 0
    assert compare_debian_versions("1:2.0-1", "1:2.0-1") == 0


@pytest.mark.parametrize(
    "left, right",
    [
        ("1.0~rc1", "1.0"),
        ("1.0", "1.0.1"),
        ("1.0", "1.0^git1"),
        ("1.0-1", "1.0-2"),
        ("2.0", "1:0.9"),
        ("2.0", "10.0"),
    ],
)
def test_rpm_versions_order(left, right):
    assert compare_rpm_versions(left, right) < 0
    assert compare_rpm_versions(right, left) > 0


def test_rpm_versions_equal():
    assert compare_rpm_versions("1.0", "1.0") == 0
    assert compare_rpm_versions("1:2.0-1", "1:2.0-1") == 0
