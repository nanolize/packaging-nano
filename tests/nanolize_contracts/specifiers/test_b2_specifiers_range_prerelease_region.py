# Pre-release admission of the ranges that specifier sets convert to, across
# set algebra: the tests of tests/test_ranges.py::TestPrereleaseRegion that
# need nothing but the public interface, with the inputs and expected values
# they have there.

from __future__ import annotations

import pytest

from packaging.ranges import VersionRange
from packaging.specifiers import SpecifierSet


def vr(spec: str, prereleases: bool | None = None) -> VersionRange:
    return SpecifierSet(spec, prereleases=prereleases).to_range()


class TestPrereleaseRegion:
    def test_difference_of_two_region_bearing_ranges(self) -> None:
        # Both operands carry an opt-in region; a - b still equals a & ~b.
        a, b = vr(">=1.0a1,<5.0"), vr(">=2.0b1")
        cand = ["1.0a1", "1.5b1", "2.0b1", "2.5b1", "4.0"]
        assert (a - b) == (a & ~b)
        assert list((a - b).filter(cand)) == list((a & ~b).filter(cand))

    def test_intersection_with_complement_equals_difference(self) -> None:
        # ``a & ~b`` grants none of b's opt-in (complement drops it) just as
        # ``a - b`` does, so the two agree even when b names a pre-release.
        a, b = vr(">=1.0"), vr(">=2.0b1")
        cand = ["1.0", "1.5b1", "2.0b1", "2.5", "2.5b1"]
        assert (a & ~b) == (a - b)
        assert list((a & ~b).filter(cand)) == list((a - b).filter(cand))
        assert list((a & ~b).filter(cand)) == ["1.0"]

    def test_union_filter_buffers_as_one_set(self) -> None:
        # The union is a single range: an in-range final makes PEP 440 buffer
        # away a non-opted pre-release, even though one operand alone (with no
        # final) would have emitted it. The opted-in pre-release still shows.
        u = vr(">=1.0,<1.8") | vr(">=1.5b1,<2.0")
        assert list(u.filter(["1.2a1", "1.7b1", "1.9"])) == ["1.7b1", "1.9"]

    def test_union_filter_emits_buffered_prerelease_when_no_final(self) -> None:
        # A pre-release in bounds but outside the opt-in region is buffered,
        # then emitted because no in-bounds final appears (the PEP 440 "only
        # available" fallback). An in-bounds final then suppresses the buffer.
        u = vr(">=1.0") | vr(">=2.0b1")
        assert list(u.filter(["1.5b1", "1.2a1"])) == ["1.5b1", "1.2a1"]
        assert list(u.filter(["1.5b1", "1.2a1", "1.3"])) == ["1.3"]

    def test_difference_minuend_with_literal_and_region(self) -> None:
        # A minuend carrying both a ``===`` literal and an autodetected opt-in
        # region keeps the literal and the region.
        minuend = vr("===wat") | vr(">=2.0b1")
        d = minuend - vr(">=3.0")
        assert "wat" in d
        assert list(d.filter(["2.0b1", "2.5b1", "2.9", "3.0"])) == [
            "2.0b1",
            "2.5b1",
            "2.9",
        ]

    def test_named_literal_prerelease_is_force_admitted(self) -> None:
        # A ``===`` literal naming a pre-release force-admits it under the
        # default policy even when a final release in the union would otherwise
        # buffer it away. contains agrees, and an explicit prereleases=False
        # still drops it.
        u = vr("===1.0a1") | vr(">=3.0")
        assert list(u.filter(["1.0a1", "3.0"])) == ["1.0a1", "3.0"]
        assert u.contains("1.0a1")
        assert list(u.filter(["1.0a1", "3.0"], prereleases=False)) == ["3.0"]

    @pytest.mark.parametrize("reverse", [False, True])
    @pytest.mark.parametrize("prereleases", [None, False, True])
    def test_named_literal_prerelease_inside_union_bounds(
        self, reverse: bool, prereleases: bool | None
    ) -> None:
        broad = vr(">=1,<2", prereleases=prereleases)
        literal = vr("===1.5a1", prereleases=prereleases)
        combined = literal | broad if reverse else broad | literal
        versions = ["1.5a1", "1.5a01", "1.5a2", "1.6"]
        expected = {
            None: ["1.5a1", "1.6"],
            False: ["1.6"],
            True: versions,
        }
        assert list(combined.filter(versions)) == expected[prereleases]

    def test_overlapping_literal_opt_in_survives_narrowing(self) -> None:
        combined = vr(">=1,<2") | vr("===1.5a1")
        versions = ["1.5a1", "1.5a2", "1.6"]
        for narrowed in (combined & vr(">=1.4"), combined - vr(">=1.7")):
            assert list(narrowed.filter(versions)) == ["1.5a1", "1.6"]

    @pytest.mark.parametrize("reverse", [False, True])
    def test_union_does_not_turn_rejected_literal_into_opt_in(
        self, reverse: bool
    ) -> None:
        broad = vr(">=1,<2")
        excluded = broad - vr("===1.5a1")
        combined = excluded | broad if reverse else broad | excluded
        assert list(combined.filter(["1.5a1", "1.6"])) == ["1.6"]

    def test_difference_excludes_other_by_bounds(self) -> None:
        # difference treats other as a bounds-only exclusion: with a shared
        # configured policy it excises the versions in other's bounds and
        # agrees with a & ~b there.
        a = SpecifierSet(">=1.0", prereleases=False).to_range()
        b = SpecifierSet(">=1.5,<2.0", prereleases=False).to_range()
        assert (a - b) == (a & ~b)
        assert "1.2" in (a - b)
        assert "1.6" not in (a - b)

    def test_region_upper_bound_clips_force_admit(self) -> None:
        # The opt-in of ``~=1.0a1`` ends below 2, so a pre-release in bounds
        # but above it is not force-admitted. After widening with >=2.5, 2.6a1
        # is in bounds yet above the opt-in, so it is buffered and then
        # suppressed by the in-bounds final 2.7.
        r = vr("~=1.0a1") | vr(">=2.5")
        assert list(r.filter(["1.5a1", "2.6a1", "2.7"])) == ["1.5a1", "2.7"]
