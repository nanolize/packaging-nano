# Migrated from tests/test_ranges.py::TestCoverageEdges and ::TestSnapBounds:
# the same inputs and expected values, reached through the public interface.

from __future__ import annotations

import pytest

from packaging.ranges import VersionRange
from packaging.version import InvalidVersion


class TestCoverageEdges:
    def test_filter_universal_two_finals(self) -> None:
        assert list(VersionRange.full().filter(["1.0", "2.0"])) == ["1.0", "2.0"]


class TestSnapBounds:
    def test_empty_range_snaps_to_itself(self) -> None:
        r = VersionRange.empty()
        assert r.snap_bounds(["1.0"]) == r

    def test_empty_range_still_parses_the_versions(self) -> None:
        with pytest.raises(InvalidVersion):
            VersionRange.empty().snap_bounds(["not a version"])

    def test_arbitrary_admission_carriage(self) -> None:
        r = VersionRange.full()
        result = r.snap_bounds(["1.0", "2.0"])
        assert result == r
        assert "wat" in result
