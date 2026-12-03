# ruff: noqa: INP001
from __future__ import annotations

from typing import Any

import pytest

from packaging.ranges import VersionRange
from packaging.specifiers import SpecifierSet
from packaging.version import InvalidVersion, Version

DIRECT_MESSAGE = (
    "cannot create 'VersionRange' instances directly; use "
    "SpecifierSet.to_range(), VersionRange.full(), "
    "VersionRange.empty(), VersionRange.singleton(), or "
    "VersionRange.from_bounds() instead"
)


def vr(spec: str, prereleases: bool | None = None) -> VersionRange:
    return SpecifierSet(spec, prereleases=prereleases).to_range()


def members(r: VersionRange, candidates: list[str]) -> list[str]:
    return [candidate for candidate in candidates if candidate in r]


def test_direct_construction_is_refused_with_and_without_arguments() -> None:
    with pytest.raises(TypeError) as bare:
        VersionRange()
    assert str(bare.value) == DIRECT_MESSAGE
    with pytest.raises(TypeError) as with_arguments:
        VersionRange(">=1.0", prereleases=True)
    assert str(with_arguments.value) == DIRECT_MESSAGE


def test_from_bounds_is_closed_by_default() -> None:
    r = VersionRange.from_bounds("1.0", "2.0")
    assert repr(r) == "<VersionRange '[1.0, 2.0]'>"
    candidates = ["0.9", "1.0", "1.5", "2.0", "2.0+local", "2.0.post1", "2.1"]
    assert members(r, candidates) == ["1.0", "1.5", "2.0"]
    assert not r.is_empty


def test_from_bounds_excluded_endpoints() -> None:
    r = VersionRange.from_bounds("1.0", "2.0", include_lower=False, include_upper=False)
    assert repr(r) == "<VersionRange '(1.0, 2.0)'>"
    candidates = ["1.0", "1.0+l", "1.0.post1", "1.5", "2.0a1", "2.0"]
    assert members(r, candidates) == ["1.0+l", "1.0.post1", "1.5", "2.0a1"]


def test_from_bounds_one_endpoint_excluded() -> None:
    lower_open = VersionRange.from_bounds("1.0", "2.0", include_lower=False)
    assert repr(lower_open) == "<VersionRange '(1.0, 2.0]'>"
    assert members(lower_open, ["1.0", "1.5", "2.0"]) == ["1.5", "2.0"]
    upper_open = VersionRange.from_bounds("1.0", "2.0", include_upper=False)
    assert repr(upper_open) == "<VersionRange '[1.0, 2.0)'>"
    assert members(upper_open, ["1.0", "1.5", "2.0"]) == ["1.0", "1.5"]


def test_from_bounds_unbounded_sides() -> None:
    lower_only = VersionRange.from_bounds("1.0")
    assert repr(lower_only) == "<VersionRange '[1.0, +inf)'>"
    assert members(lower_only, ["0.9", "1.0", "999"]) == ["1.0", "999"]
    upper_only = VersionRange.from_bounds(None, "2.0")
    assert repr(upper_only) == "<VersionRange '(-inf, 2.0]'>"
    assert members(upper_only, ["0.dev0", "2.0", "2.1"]) == ["0.dev0", "2.0"]
    upper_open = VersionRange.from_bounds(upper=Version("2.0"), include_upper=False)
    assert repr(upper_open) == "<VersionRange '(-inf, 2.0)'>"
    assert members(upper_open, ["1.9", "2.0"]) == ["1.9"]


def test_from_bounds_without_bounds_is_the_version_only_full_range() -> None:
    r = VersionRange.from_bounds()
    assert r == VersionRange.full(admit_arbitrary=False)
    assert r != VersionRange.full()
    assert "1.0" in r
    assert "wat" not in r
    # An unbounded side ignores its inclusion flag.
    assert VersionRange.from_bounds(include_lower=False, include_upper=False) == r


def test_from_bounds_inverted_bounds_are_empty() -> None:
    r = VersionRange.from_bounds("2.0", "1.0")
    assert r.is_empty
    assert r == VersionRange.empty()
    assert members(r, ["1.0", "1.5", "2.0"]) == []


def test_from_bounds_equal_bounds() -> None:
    closed = VersionRange.from_bounds("1.0", "1.0")
    assert closed == VersionRange.singleton("1.0")
    assert members(closed, ["0.9", "1.0", "1.0+local", "1.1"]) == ["1.0"]
    lower_open = VersionRange.from_bounds("1.0", "1.0", include_lower=False)
    upper_open = VersionRange.from_bounds("1.0", "1.0", include_upper=False)
    assert lower_open == VersionRange.empty()
    assert upper_open == VersionRange.empty()
    assert "1.0" not in lower_open
    assert "1.0" not in upper_open


def test_from_bounds_accepts_version_objects() -> None:
    from_versions = VersionRange.from_bounds(Version("1.0"), Version("2.0"))
    assert from_versions == VersionRange.from_bounds("1.0", "2.0")
    assert from_versions == VersionRange.from_bounds("1.0.0", "2")


def test_from_bounds_carries_the_configured_policy() -> None:
    excluding = VersionRange.from_bounds("1.0", "2.0", prereleases=False)
    assert repr(excluding) == "<VersionRange '[1.0, 2.0]' pre=False>"
    assert excluding.contains("1.5") is True
    assert excluding.contains("1.5a1") is False
    assert VersionRange.from_bounds("1.0", "2.0").contains("1.5a1") is True
    assert excluding != VersionRange.from_bounds("1.0", "2.0")
    # The policy also rides on the empty range that inverted bounds give.
    inverted = VersionRange.from_bounds("2.0", "1.0", prereleases=True)
    assert inverted == VersionRange.empty(prereleases=True)
    assert inverted != VersionRange.empty()


@pytest.mark.parametrize(
    ("lower", "upper"), [("nope", None), ("1.0", "nope"), (None, "1.x.y")]
)
def test_from_bounds_rejects_invalid_version_strings(
    lower: str | None, upper: str | None
) -> None:
    with pytest.raises(InvalidVersion):
        VersionRange.from_bounds(lower, upper)


def test_from_bounds_floor_collapses_only_when_included() -> None:
    included = VersionRange.from_bounds("0.dev0", "1.0")
    assert included == VersionRange.from_bounds(None, "1.0")
    assert repr(included) == "<VersionRange '(-inf, 1.0]'>"
    excluded = VersionRange.from_bounds("0.dev0", "1.0", include_lower=False)
    assert repr(excluded) == "<VersionRange '(0.dev0, 1.0]'>"
    assert "0.dev0" in included
    assert "0.dev0" not in excluded


def test_from_bounds_prerelease_bound_does_not_opt_in_filter() -> None:
    r = VersionRange.from_bounds("1.0a1", "2.0")
    assert r.contains("1.0a1") is True
    assert list(r.filter(["1.0a1", "1.5", "1.6b1"])) == ["1.5"]
    # With no final in range the buffered pre-releases are released.
    assert list(r.filter(["1.0a1", "1.6b1"])) == ["1.0a1", "1.6b1"]
    # The specifier spelling of the same lower bound does opt in.
    assert list(vr(">=1.0a1").filter(["1.0a1", "1.5", "1.6b1"])) == [
        "1.0a1",
        "1.5",
        "1.6b1",
    ]


def test_singleton_normalizes_and_is_strict() -> None:
    assert VersionRange.singleton("1.0") == VersionRange.singleton("1.0.0")
    assert VersionRange.singleton("1.0") == VersionRange.singleton(Version("1"))
    assert repr(VersionRange.singleton("1.0.0-ALPHA1")) == (
        "<VersionRange '[1.0.0a1, 1.0.0a1]'>"
    )
    local = VersionRange.singleton("1.0+abc")
    assert members(local, ["1.0", "1.0+abc", "1.0+abd"]) == ["1.0+abc"]
    epoch = VersionRange.singleton("1!2.0")
    assert members(epoch, ["2.0", "1!2.0", "1!2.0.post1"]) == ["1!2.0"]


def test_singleton_prerelease_under_each_policy() -> None:
    default = VersionRange.singleton("1.0a1")
    assert default.is_empty is False
    assert default.contains("1.0a1") is True
    excluding = VersionRange.singleton("1.0a1", prereleases=False)
    assert excluding.is_empty is True
    assert excluding.contains("1.0a1") is False
    assert excluding.contains("1.0a1", prereleases=True) is True


@pytest.mark.parametrize(
    ("spec", "prereleases", "expected"),
    [
        (">=2,<1", None, True),
        (">=1,<2", None, False),
        ("==1.0a1", False, True),
        ("==1.0a1", None, False),
        ("==1.0a1", True, False),
        ("", None, False),
        ("===wat", None, False),
    ],
)
def test_is_empty_of_ranges_built_from_specifiers(
    spec: str, prereleases: bool | None, expected: bool
) -> None:
    assert vr(spec, prereleases).is_empty is expected


def test_is_empty_of_constructors() -> None:
    assert VersionRange.empty().is_empty is True
    assert VersionRange.empty(prereleases=False).is_empty is True
    assert VersionRange.full().is_empty is False
    assert VersionRange.full(admit_arbitrary=False).is_empty is False
    assert VersionRange.full().complement().is_empty is True
    assert VersionRange.singleton("1.0").is_empty is False


@pytest.mark.parametrize(
    ("spec", "expected"),
    [
        (">=1.0,<2.0", "<VersionRange '[1.0, 2.0.dev0)'>"),
        ("", "<VersionRange '(-inf, +inf)' arbitrary>"),
        (">=2.0,<1.0", "<VersionRange '(empty)'>"),
        ("~=1.4.2", "<VersionRange '[1.4.2, 1.5.dev0)'>"),
        ("==1.2.*", "<VersionRange '[1.2.dev0, 1.3.dev0)'>"),
        ("===wat", "<VersionRange '{wat}'>"),
        (">=1.0a1", "<VersionRange '[1.0a1, +inf)' pre-region='[1.0a1, +inf)'>"),
    ],
)
def test_repr_of_ranges_built_from_specifiers(spec: str, expected: str) -> None:
    assert repr(vr(spec)) == expected


def test_repr_of_constructors_and_combinations() -> None:
    assert repr(VersionRange.empty()) == "<VersionRange '(empty)'>"
    assert repr(VersionRange.full()) == "<VersionRange '(-inf, +inf)' arbitrary>"
    assert repr(VersionRange.full(admit_arbitrary=False)) == (
        "<VersionRange '(-inf, +inf)'>"
    )
    assert repr(~VersionRange.full()) == "<VersionRange '(empty)' arbitrary>"
    assert repr(VersionRange.singleton("1.2.3")) == "<VersionRange '[1.2.3, 1.2.3]'>"
    union = VersionRange.singleton("1.0") | VersionRange.singleton("2.0")
    assert repr(union) == "<VersionRange '[1.0, 1.0] | [2.0, 2.0]'>"
    assert repr(~VersionRange.singleton("1.0")) == (
        "<VersionRange '(-inf, 1.0) | (1.0, +inf)'>"
    )
    assert repr(vr(">=1.0", prereleases=False)) == (
        "<VersionRange '[1.0, +inf)' pre=False>"
    )


def test_equal_ranges_from_different_spellings_hash_alike() -> None:
    left = vr(">1.0a1")
    right = vr(">=1.0a2.dev0")
    assert left == right
    assert hash(left) == hash(right)
    assert len({left, right}) == 1


def test_equality_reads_more_than_the_version_set() -> None:
    # Same versions, but only one of them opts ``.dev`` releases in.
    assert vr("<=1.0") != vr("<1.0.post0.dev0")
    # The arbitrary-string flag and the configured policy are part of it.
    assert VersionRange.full() != VersionRange.full(admit_arbitrary=False)
    assert vr(">=1.0") != vr(">=1.0", prereleases=True)
    assert vr(">=1.0", prereleases=True) == vr(">=1.0", prereleases=True)
    assert ~VersionRange.full() != VersionRange.empty()


def test_ranges_work_as_set_members_and_dict_keys() -> None:
    ranges = {
        VersionRange.singleton("1.0"),
        VersionRange.singleton(Version("1.0")),
        VersionRange.singleton("1.0.0"),
        VersionRange.singleton("2.0"),
    }
    assert len(ranges) == 2
    table = {vr(">=1.0,<2.0"): "one", vr(">=2.0"): "two"}
    assert table[vr("<2.0,>=1.0")] == "one"
    assert table[VersionRange.from_bounds("1.0").intersection(vr(">=2.0"))] == "two"


def test_equality_with_other_types_is_false() -> None:
    r = vr(">=1.0,<2.0")
    text: Any = ">=1.0,<2.0"
    specifiers: Any = SpecifierSet(">=1.0,<2.0")
    nothing: Any = None
    assert (r == text) is False
    assert (r != text) is True
    assert (r == specifiers) is False
    assert (r == nothing) is False
