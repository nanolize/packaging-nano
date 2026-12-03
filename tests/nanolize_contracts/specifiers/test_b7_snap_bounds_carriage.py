"""What a snapped range of a specifier set keeps of the range it came from.

Each test stands for the test of the same name in
``tests/test_ranges.py::TestSnapBounds``. The originals read private
attributes of the result (its bounds, its ``===`` literals, its opt-in region
and its configured policy); here the same facts are read through the public
interface: equality of two ranges compares all of them, and
``VersionRange.from_bounds`` builds the interval with the expected endpoints.
"""

from __future__ import annotations

import pytest

from packaging.ranges import VersionRange
from packaging.specifiers import SpecifierSet
from packaging.version import Version


def vr(spec: str, prereleases: bool | None = None) -> VersionRange:
    return SpecifierSet(spec, prereleases=prereleases).to_range()


@pytest.mark.parametrize(
    "versions",
    [
        ["1.2", "1.5", "1.8"],
        ["1.8", "1.2", "1.5", "1.2"],
        ["1.2", Version("1.8")],
    ],
)
def test_finite_bounds_move_inward(versions: list[Version | str]) -> None:
    result = vr(">=1.0,<2.0").snap_bounds(versions)
    # The closed interval from 1.2 to 1.8.
    assert result == VersionRange.from_bounds("1.2", "1.8")


def test_admitted_literal_carriage() -> None:
    r = vr(">=1.0,<2.0") | vr("===wat")
    result = r.snap_bounds(["1.2", "1.8"])
    assert result == VersionRange.from_bounds("1.2", "1.8") | vr("===wat")
    assert result.contains("wat")


def test_rejected_literal_carriage() -> None:
    r = vr(">=1.0,<2.0") - vr("===1.5")
    result = r.snap_bounds(["1.2", "1.5", "1.8"])
    assert result == VersionRange.from_bounds("1.2", "1.8") - vr("===1.5")
    assert result.contains("1.5") is False


def test_pre_region_carriage() -> None:
    # A final release next to a pre-release shows the opt-in: without it the
    # pre-release would be held back.
    r = vr(">=1.0a1,<2.0")
    assert list(r.filter(["1.5a1", "1.6"])) == ["1.5a1", "1.6"]
    result = r.snap_bounds(["1.0a1", "1.5"])
    assert list(result.filter(["1.2a1", "1.4"])) == ["1.2a1", "1.4"]
    assert list(result.filter(["1.0a1"])) == ["1.0a1"]


def test_configured_policy_carriage() -> None:
    r = vr(">=1.0,<2.0", prereleases=False)
    result = r.snap_bounds(["1.2", "1.8"])
    assert result == VersionRange.from_bounds("1.2", "1.8", prereleases=False)
    assert result != VersionRange.from_bounds("1.2", "1.8")
    # Under the default policy a lone pre-release would be let through.
    assert list(result.filter(["1.5a1"])) == []


@pytest.mark.parametrize("prereleases", [None, True, False])
@pytest.mark.parametrize(
    ("versions", "upper"),
    [(["1.5a1"], "1.5a1"), (["1.5a1", "1.5"], "1.5")],
)
def test_prerelease_policy_does_not_choose_endpoints(
    prereleases: bool | None, versions: list[str], upper: str
) -> None:
    r = vr(">=1.0,<2.0", prereleases=prereleases)
    result = r.snap_bounds(versions)
    # The closed interval from 1.5a1 to the highest version given.
    assert result == VersionRange.from_bounds("1.5a1", upper, prereleases=prereleases)
    assert result.contains("1.5a1") == r.contains("1.5a1")
    assert result.contains("1.5a1", prereleases=True)
    assert list(result.filter(versions)) == list(r.filter(versions))
