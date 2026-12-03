"""Snapping the range of a specifier set to a list of known versions.

Each test stands for the test of the same name in
``tests/test_ranges.py::TestSnapBounds`` (the last one in ``TestFromBounds``)
and reaches its ranges the way a user does: ``SpecifierSet(...).to_range()``.
"""

from __future__ import annotations

import pytest

from packaging.ranges import VersionRange
from packaging.specifiers import SpecifierSet
from packaging.version import InvalidVersion, Version


def vr(spec: str, prereleases: bool | None = None) -> VersionRange:
    return SpecifierSet(spec, prereleases=prereleases).to_range()


def test_keeps_unbounded_end() -> None:
    r = vr(">=1.0")
    assert r.snap_bounds(["1.2", "1.5"]) == vr(">=1.2")


def test_segment_holding_none_of_them_is_kept() -> None:
    r = vr(">=1.0,<2.0")
    assert r.snap_bounds(["5.0", "6.0"]) == r


def test_no_versions_leaves_the_range_alone() -> None:
    r = vr(">=1.0,<2.0")
    assert r.snap_bounds([]) == r


def test_unparsable_version_raises() -> None:
    with pytest.raises(InvalidVersion):
        vr(">=1.0").snap_bounds(["not a version"])


def test_multi_segment_independent() -> None:
    r = vr(">=1.0,<2.0") | vr(">=3.0,<4.0")
    result = r.snap_bounds(["1.5", "3.5"])
    expected = VersionRange.singleton("1.5") | VersionRange.singleton("3.5")
    assert result == expected


@pytest.mark.parametrize("opt_in", [False, True])
def test_preserves_prerelease_opt_in_for_later_union(opt_in: bool) -> None:
    r = vr(">=1.5a1,<1.5b1")
    if not opt_in:
        r = ~~r

    result = r.snap_bounds(["1.5a2"])
    assert list(result.filter(["1.5a2"])) == ["1.5a2"]

    combined = result | VersionRange.singleton("2.0")
    versions = ["1.5a2", "2.0"]
    expected = versions if opt_in else ["2.0"]
    assert list(combined.filter(versions)) == expected


def test_result_is_subset() -> None:
    r = vr(">=1.0,<2.0")
    result = r.snap_bounds(["1.2", "1.5", "1.8"])
    assert result.is_subset(r)


def test_agrees_on_given_versions() -> None:
    r = vr(">=1.0,<2.0")
    versions = ["0.5", "1.0", "1.5", "1.9", "2.0", "3.0"]
    result = r.snap_bounds(versions)
    for v in versions:
        assert result.contains(v) == r.contains(v)


def test_gap_round_trips_to_singleton() -> None:
    versions = [Version("1.0"), Version("2.0"), Version("3.0")]
    gap = vr(">1.0,<3.0")
    assert gap.snap_bounds(versions) == VersionRange.singleton("2.0")


def test_bounds_only_admits_post_of_lower() -> None:
    r = VersionRange.from_bounds("1.0", "2.0", include_lower=False)
    assert Version("1.0.post1") in r
    assert Version("1.0.post1") not in vr(">1.0,<2.0")
