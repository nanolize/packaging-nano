# ruff: noqa: INP001
from __future__ import annotations

import pytest

from packaging.ranges import RangeRelation


class TestRangeRelation:
    def test_flags_are_read_only(self) -> None:
        # Members are process-wide singletons, so a writable flag would let
        # one caller rewrite every later answer.
        assert RangeRelation.SUBSET.is_subset is True
        with pytest.raises(AttributeError):
            # Deliberately assign to a read-only property to check refusal.
            RangeRelation.SUBSET.is_subset = False  # type: ignore[misc]
        # The refused assignment left the answer as it was.
        assert RangeRelation.SUBSET.is_subset is True
