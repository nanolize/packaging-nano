"""Set laws that ranges built from specifier sets deliberately do not keep.

Stands for tests of tests/test_ranges.py (TestDeliberateNonIdentities) that
build every range with ``SpecifierSet(...).to_range()``.
"""

from __future__ import annotations

from packaging.ranges import VersionRange
from packaging.specifiers import SpecifierSet


def vr(spec: str, prereleases: bool | None = None) -> VersionRange:
    return SpecifierSet(spec, prereleases=prereleases).to_range()


class TestDeliberateNonIdentities:
    """Laws that clipping the pre-release opt-in trades away, each with the
    canonical witness."""

    def test_absorption_keeps_inner_opt_in(self) -> None:
        # a & (a | b) and a | (a & b) keep b's opt-in inside a's bounds, so
        # they do not collapse back to a.
        a, b = vr(">=1.0"), vr(">=2.0b1")
        cand = ["2.5b1", "3.0"]
        assert a & (a | b) != a
        assert list((a & (a | b)).filter(cand)) == ["2.5b1", "3.0"]
        assert a | (a & b) != a
        assert list((a | (a & b)).filter(cand)) == ["2.5b1", "3.0"]
        assert list(a.filter(cand)) == ["3.0"]

    def test_union_does_not_distribute_over_intersection(self) -> None:
        # a | (b & c) carries less opt-in than (a | b) & (a | c).
        a, b, c = vr(">=1.0"), vr(">=2.0b1,<3"), vr(">=3.5")
        lhs = a | (b & c)
        rhs = (a | b) & (a | c)
        assert lhs != rhs
        assert list(lhs.filter(["2.5b1", "2.6"])) == ["2.6"]
        assert list(rhs.filter(["2.5b1", "2.6"])) == ["2.5b1", "2.6"]

    def test_excluded_middle_and_union_with_full_overshoot(self) -> None:
        # a | ~a and a | full() carry a's opt-in, which full() (with no eager
        # admission) does not, so neither equals full().
        b = vr(">=2.0b1")
        assert b | ~b != VersionRange.full()
        assert b | VersionRange.full() != VersionRange.full()
