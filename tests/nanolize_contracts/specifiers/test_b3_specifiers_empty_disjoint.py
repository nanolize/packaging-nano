"""Specifier sets that no version satisfies give ranges disjoint from all.

Stands for a test of tests/test_ranges.py (TestSetRelations) whose assertion
on the private bounds of a range is written here as ``is_empty``; every
range is built with ``SpecifierSet(...).to_range()``.
"""

from __future__ import annotations

import pytest

from packaging.ranges import VersionRange
from packaging.specifiers import SpecifierSet


def vr(spec: str, prereleases: bool | None = None) -> VersionRange:
    return SpecifierSet(spec, prereleases=prereleases).to_range()


class TestSetRelations:
    @pytest.mark.parametrize(
        "spec",
        [
            "<0.dev0",  # Below the minimum version.
            ">=2,<1",  # Reversed endpoints.
            ">1a1,<1a2.dev0",  # Ordered endpoints with no version between them.
        ],
    )
    def test_empty_ranges_are_disjoint(self, spec: str) -> None:
        empty = vr(spec)
        whole = VersionRange.full(admit_arbitrary=False)
        assert empty.is_empty
        assert empty.is_disjoint(whole)
        assert whole.is_disjoint(empty)
