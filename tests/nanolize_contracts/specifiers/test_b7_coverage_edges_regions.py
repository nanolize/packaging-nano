"""Ranges of specifier sets that differ only in their pre-release opt-in.

Each test stands for the test of the same name in
``tests/test_ranges.py::TestCoverageEdges``. The originals compare private
attributes of the ranges (their bounds, their opt-in region); here the same
facts are read through the public interface: complementing a range twice
keeps its versions and drops its opt-in region, and equality of two ranges
compares both.
"""

from __future__ import annotations

from packaging.ranges import VersionRange
from packaging.specifiers import SpecifierSet


def vr(spec: str, prereleases: bool | None = None) -> VersionRange:
    return SpecifierSet(spec, prereleases=prereleases).to_range()


def test_floor_exclusive_upper_is_empty() -> None:
    # ``<0.dev0`` excludes the smallest version: the canonical empty range,
    # which carries no opt-in region either.
    r = vr("<0.dev0")
    assert r.is_empty
    assert r == VersionRange.empty()


def test_exact_equals_successor_interval_bounds() -> None:
    # ``==1.0`` and ``>=1.0,<1.0.post0.dev0`` hold the same versions; the dev
    # expression carries an opt-in region, so they stay unequal.
    a, b = vr("==1.0"), vr(">=1.0,<1.0.post0.dev0")
    assert ~~a == ~~b
    assert a != b
    assert ~~a == a
    assert ~~b != b


def test_lte_and_post_dev_upper_same_bounds() -> None:
    # ``<=1.0`` and ``<1.0.post0.dev0`` hold the same versions; only the
    # opt-in region tells them apart.
    a, b = vr("<=1.0"), vr("<1.0.post0.dev0")
    assert ~~a == ~~b
    assert list(a.filter(["1.0.dev1", "0.9"])) == ["0.9"]
    assert list(b.filter(["1.0.dev1", "0.9"])) == ["1.0.dev1", "0.9"]


def test_ge_floor_is_canonical_full() -> None:
    # ``>=0.dev0`` admits every version, so it spans what the full range of
    # versions spans and its complement is empty.
    r = vr(">=0.dev0")
    assert ~~r == VersionRange.full(admit_arbitrary=False)
    assert (~r).is_empty


def test_eq_ranges_filter_identically() -> None:
    # Two ranges with the same versions but a different opt-in region must
    # not compare equal, so equal ranges always filter the same.
    autodetect_true = vr(">=1.0a1") & vr(">=2.0")
    autodetect_none = vr(">=2.0")
    assert ~~autodetect_true == ~~autodetect_none
    assert autodetect_true != autodetect_none
    assert hash(autodetect_true) != hash(autodetect_none)
    assert list(autodetect_true.filter(["2.0", "2.5a1"])) != list(
        autodetect_none.filter(["2.0", "2.5a1"])
    )


def test_eq_full_region_mismatch() -> None:
    # ``>=0.dev0`` names a pre-release across the whole line, so it carries
    # an opt-in region; ``full(admit_arbitrary=False)`` holds the same
    # versions, admits no arbitrary string either, and carries none.
    b = vr(">=0.dev0")
    c = VersionRange.full(admit_arbitrary=False)
    assert ~~b == ~~c
    assert ("wat" in b) == ("wat" in c)
    assert b != c
    assert list(b.filter(["0.dev0", "1.0"])) != list(c.filter(["0.dev0", "1.0"]))
