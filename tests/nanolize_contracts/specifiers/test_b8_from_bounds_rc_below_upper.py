# This file is dual licensed under the terms of the Apache License, Version
# 2.0, and the BSD License. See the LICENSE file in the root of this repository
# for complete details.

"""Stands for test_bounds_only_admits_rc_below_upper of tests/test_ranges.py.

The original test with the helper of its file that it uses, reached through
the public names ``SpecifierSet.to_range``, ``VersionRange.from_bounds`` and
``Version`` alone.
"""

from __future__ import annotations

from packaging.ranges import VersionRange
from packaging.specifiers import SpecifierSet
from packaging.version import Version


def vr(spec: str, prereleases: bool | None = None) -> VersionRange:
    return SpecifierSet(spec, prereleases=prereleases).to_range()


class TestFromBounds:
    def test_bounds_only_admits_rc_below_upper(self) -> None:
        r = VersionRange.from_bounds("1.0", "2.0")
        assert Version("2.0rc1") in r
        assert Version("2.0rc1") not in vr(">=1.0,<2.0")
