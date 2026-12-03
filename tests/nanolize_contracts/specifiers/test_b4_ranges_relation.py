# ruff: noqa: INP001
# This file is dual licensed under the terms of the Apache License, Version
# 2.0, and the BSD License. See the LICENSE file in the root of this repository
# for complete details.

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
    def test_covered_interval_beside_a_separated_one(self) -> None:
        # The first interval is covered and the second is not, so the walk
        # finishes with an overlap recorded and a left interval unmatched.
        split = vr(">=1.0,<1.2") | vr(">=5.0,<6.0")
        assert split.relation(vr(">=1.0,<2.0")) is RangeRelation.OVERLAPPING

    @pytest.mark.parametrize(
        ("left", "right"),
        [
            (">=1.5,<1.8", ">=1.0,<2.0"),
            (">=1.0,<2.0", ">=1.5,<1.8"),
            (">=1.0,<2.0", ">=1.5,<2.5"),
            (">=1.0,<2.0", ">=3.0,<4.0"),
            (">=1.0,<2.0", ">=1.0,<2.0"),
            (">=2.0,<1.0", ">=1.0"),
            (">=1.0", ">=2.0,<1.0"),
            (">=1.0,<2.0,!=1.5", ">=1.0,<2.0"),
        ],
    )
    def test_agrees_with_the_predicates(self, left: str, right: str) -> None:
        a, b = vr(left), vr(right)
        relation = a.relation(b)

        assert relation.is_subset == a.is_subset(b)
        assert relation.is_disjoint == a.is_disjoint(b)

        # There is no superset member; reversing the operands answers it.
        assert b.relation(a).is_subset == a.is_superset(b)

    @pytest.mark.parametrize(
        ("left", "right", "expected"),
        [
            (">=1.2,<1.8", ">=1.0,<2.0", RangeRelation.SUBSET),
            (">=1.0,<2.0", ">=1.5,<2.5", RangeRelation.OVERLAPPING),
            (">=1.0,<2.0", ">=3.0,<4.0", RangeRelation.DISJOINT),
            # Only pre-releases are in range, which the policy excludes.
            ("==1.0a1", ">=1.0", RangeRelation.EMPTY),
        ],
    )
    def test_prerelease_excluding_policy(
        self, left: str, right: str, expected: RangeRelation
    ) -> None:
        # An excluding pre-release policy requires the algebra fallback.
        a, b = vr(left, prereleases=False), vr(right, prereleases=False)
        relation = a.relation(b)

        assert relation is expected
        assert relation.is_subset == a.is_subset(b)
        assert relation.is_disjoint == a.is_disjoint(b)

    def test_literal_ranges(self) -> None:
        a = vr("===a")
        ab = vr("===a") | vr("===b")
        assert a.relation(ab) is RangeRelation.SUBSET
        assert ab.relation(a) is RangeRelation.OVERLAPPING
        assert a.relation(vr("===b")) is RangeRelation.DISJOINT

    def test_literal_on_one_side_only(self) -> None:
        # A literal on either operand alone still defers to the predicates:
        # the walk would miss ``===1.0``, whose member no bounds cover.
        plain, literal = vr(">=1.0"), vr("===1.0")
        assert plain.relation(literal) is RangeRelation.OVERLAPPING
        assert literal.relation(plain) is RangeRelation.SUBSET

    # relation checks the policy before it picks a path, so a plain other
    # (``None``) and a non-plain one (``False``) raise from the same place.
    @pytest.mark.parametrize("other_policy", [None, False])
    def test_policy_mismatch_raises(self, other_policy: bool | None) -> None:
        left = vr(">=1.0", prereleases=True)
        right = vr("<2.0", prereleases=other_policy)
        with pytest.raises(ValueError, match="different"):
            left.relation(right)

    def test_wrong_type_raises(self) -> None:
        with pytest.raises(TypeError, match="expected VersionRange"):
            # Deliberately pass an invalid type to check the public error.
            vr(">=1.0").relation("x")  # type: ignore[arg-type]
