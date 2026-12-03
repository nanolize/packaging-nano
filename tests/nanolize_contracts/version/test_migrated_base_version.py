"""Original tests of the version base comparisons, through the public Version."""

from __future__ import annotations

import pytest

from packaging.version import Version


class OtherVersion(Version):
    """Another version class a user can write: a subclass of the public one."""


@pytest.mark.parametrize(
    "op", ["__lt__", "__le__", "__eq__", "__ge__", "__gt__", "__ne__"]
)
def test_base_version_notimplemented_with_non_base_version(op: str) -> None:
    v = Version("1.0")
    assert getattr(v, op)(1) is NotImplemented


def test_base_version_hash() -> None:
    v = Version("1.0")
    assert isinstance(hash(v), int)


def test_base_version_ne_with_base_version() -> None:
    v1 = Version("1.0")
    v2 = Version("2.0")
    assert v1 != v2


def test_version_compare_with_base_version_subclass() -> None:
    v1 = Version("1.0")
    v2 = OtherVersion("1.0")

    # All comparisons should work with compatible keys
    assert v1 == v2
    assert v1 <= v2
    assert v1 >= v2
    assert v1 == v2
    assert not (v1 < v2)
    assert not (v1 > v2)

    # Test with different versions to exercise != path
    v3 = Version("1.0")
    v4 = OtherVersion("2.0")
    assert v3 != v4
