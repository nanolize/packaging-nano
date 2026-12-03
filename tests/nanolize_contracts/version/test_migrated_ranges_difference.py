"""Original tests of range subtraction, through the public VersionRange."""

from __future__ import annotations

import pytest

from packaging.ranges import VersionRange
from packaging.specifiers import SpecifierSet
from packaging.version import Version


@pytest.mark.parametrize("right_is_empty", [False, True])
def test_empty_interval_contributes_no_difference(right_is_empty: bool) -> None:
    # (1, 1]: lower excluded, upper included, so it holds no version.
    left = VersionRange.from_bounds(
        Version("1"), Version("1"), include_lower=False, include_upper=True
    )
    right = (
        VersionRange.empty()
        if right_is_empty
        else VersionRange.from_bounds(Version("2"), Version("3"))
    )

    result = left - right
    assert result.is_empty
    assert result == VersionRange.empty()
    assert Version("1") not in result


def test_subtraction_drops_a_gap_below_a_boundary_successor() -> None:
    # ``>1a1`` leaves out the post-releases of 1a1, so nothing lies between
    # that bound and 1a2.dev0.
    left = SpecifierSet(">1a1,<=2").to_range()
    right = SpecifierSet(">=1a2.dev0,<1a3.dev0").to_range()

    result = left - right

    # The apparent gap ends at the first version after the synthetic boundary.
    assert result == SpecifierSet(">=1a3.dev0,<=2").to_range()
    assert Version("1a1.post1") not in result
    assert Version("1a2.dev0") not in result
    assert Version("1a3.dev0") in result
    assert Version("2") in result
