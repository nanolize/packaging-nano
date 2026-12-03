# Migrated from tests/test_ranges.py::TestFromBounds: the pre-release policy
# given to from_bounds, as contains() shows it.  The originals' reads of the
# private policy attribute are left out.

from __future__ import annotations

from packaging.ranges import VersionRange


class TestFromBounds:
    def test_prereleases_false_excludes(self) -> None:
        r = VersionRange.from_bounds("1.0", "2.0", prereleases=False)
        assert not r.contains("1.5a1")

    def test_prereleases_true_admits(self) -> None:
        r = VersionRange.from_bounds("1.0", "2.0", prereleases=True)
        assert r.contains("1.5a1")
