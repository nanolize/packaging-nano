"""Operations that shed the pre-release opt-in of a range: public part only.

Stands for tests of tests/test_ranges.py (TestDeliberateNonIdentities) whose
assertions on the private opt-in field of a range are written here as what
filter yields; every range is built with ``SpecifierSet(...).to_range()``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from packaging.specifiers import SpecifierSet

if TYPE_CHECKING:
    from packaging.ranges import VersionRange


def vr(spec: str, prereleases: bool | None = None) -> VersionRange:
    return SpecifierSet(spec, prereleases=prereleases).to_range()


class TestDeliberateNonIdentities:
    """Laws that clipping the pre-release opt-in trades away, each with the
    canonical witness."""

    def test_double_complement_is_erasure_not_identity(self) -> None:
        # ~~b keeps b's versions but drops its opt-in, so it is not b.
        b = vr(">=2.0b1")
        cand = ["2.5b1", "3.0"]
        assert ~~b != b
        # Without the opt-in the final suppresses the buffered pre-release.
        assert list((~~b).filter(cand)) == ["3.0"]
        assert list(b.filter(cand)) == ["2.5b1", "3.0"]

    def test_double_difference_sheds_opt_in(self) -> None:
        # a - (a - b) drops b's opt-in (each difference is an exclusion),
        # while a & b keeps it.
        a, b = vr(">=1.0"), vr(">=2.0b1")
        cand = ["2.5b1", "3.0"]
        assert a - (a - b) != a & b
        assert list((a - (a - b)).filter(cand)) == ["3.0"]
        assert list((a & b).filter(cand)) == ["2.5b1", "3.0"]
