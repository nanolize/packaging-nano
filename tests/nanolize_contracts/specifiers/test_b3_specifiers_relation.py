"""The relation between two ranges built from specifier sets.

Stands for tests of tests/test_ranges.py (TestRelation) that build every
range with ``SpecifierSet(...).to_range()``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from packaging.ranges import RangeRelation
from packaging.specifiers import SpecifierSet

if TYPE_CHECKING:
    from packaging.ranges import VersionRange


def vr(spec: str, prereleases: bool | None = None) -> VersionRange:
    return SpecifierSet(spec, prereleases=prereleases).to_range()


class TestRelation:
    @pytest.mark.parametrize("spec", ["<0", "", ">=1", "===legacy"])
    @pytest.mark.parametrize("prereleases", [None, False, True])
    def test_identity_and_equal_bounds(
        self, spec: str, prereleases: bool | None
    ) -> None:
        source = vr(spec, prereleases)
        equivalent = vr(spec, prereleases)
        expected = RangeRelation.EMPTY if source.is_empty else RangeRelation.SUBSET

        assert source.relation(source) is expected
        assert source.relation(equivalent) is expected

    @pytest.mark.parametrize(
        ("left", "right", "expected"),
        [
            # A single interval inside a single interval, and the reverse.
            (">=1.5,<1.8", ">=1.0,<2.0", RangeRelation.SUBSET),
            (">=1.0,<2.0", ">=1.5,<1.8", RangeRelation.OVERLAPPING),
            # Partial overlap on either side.
            (">=1.0,<2.0", ">=1.5,<2.5", RangeRelation.OVERLAPPING),
            (">=1.5,<2.5", ">=1.0,<2.0", RangeRelation.OVERLAPPING),
            # Separated, with self below and above other.
            (">=1.0,<2.0", ">=3.0,<4.0", RangeRelation.DISJOINT),
            (">=3.0,<4.0", ">=1.0,<2.0", RangeRelation.DISJOINT),
            # Touching but sharing no version, then sharing the endpoint.
            (">=1.0,<2.0", ">=2.0,<3.0", RangeRelation.DISJOINT),
            (">=1.0,<=2.0", ">=2.0,<3.0", RangeRelation.OVERLAPPING),
            # Identical bounds, which is containment both ways.
            (">=1.0,<2.0", ">=1.0,<2.0", RangeRelation.SUBSET),
            # An exclusion splits self into two intervals, both covered; the
            # other way round self spans the hole the exclusion leaves, which
            # no single interval covers.
            (">=1.0,<2.0,!=1.5", ">=1.0,<2.0", RangeRelation.SUBSET),
            (">=1.0,<2.0", ">=1.0,<2.0,!=1.5", RangeRelation.OVERLAPPING),
            # Two intervals a side, matched pairwise, so the walk advances
            # both pointers before it runs out.
            (">=1.0,<2.0,!=1.5", ">=1.0,<2.0,!=1.5", RangeRelation.SUBSET),
            # An empty self is EMPTY whatever other is; an empty other shares
            # nothing.
            (">=2.0,<1.0", ">=1.0", RangeRelation.EMPTY),
            (">=2.0,<1.0", ">=2.0,<1.0", RangeRelation.EMPTY),
            (">=1.0", ">=2.0,<1.0", RangeRelation.DISJOINT),
        ],
    )
    def test_plain_ranges(self, left: str, right: str, expected: RangeRelation) -> None:
        assert vr(left).relation(vr(right)) is expected
