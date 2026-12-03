# What tests/test_ranges.py::TestSetAlgebra::
# test_subtraction_does_not_construct_a_complement asserts of the public
# interface: the values of a subtraction and of the subset and superset
# relations. That no complement is built on the way is not checked here.

from __future__ import annotations

import pytest

from packaging.specifiers import SpecifierSet


class TestSetAlgebra:
    @pytest.mark.parametrize("prereleases", [None, False, True])
    def test_subtraction_does_not_construct_a_complement(
        self,
        prereleases: bool | None,
    ) -> None:
        first = SpecifierSet(">=1,<5", prereleases=prereleases).to_range()
        second = SpecifierSet("!=2,!=4", prereleases=prereleases).to_range()
        expected = first & ~second

        assert first - second == expected
        assert first.is_subset(second) is expected.is_empty
        assert second.is_superset(first) is expected.is_empty
