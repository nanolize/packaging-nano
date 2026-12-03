# ruff: noqa: INP001
from __future__ import annotations

import operator
from typing import TYPE_CHECKING, Any

import pytest

from packaging.ranges import RangeRelation, VersionRange
from packaging.specifiers import SpecifierSet
from packaging.version import InvalidVersion, Version

if TYPE_CHECKING:
    from collections.abc import Callable

MISMATCH = (
    "Cannot combine VersionRange operands with different "
    "pre-release policies: None and False"
)


def vr(spec: str, prereleases: bool | None = None) -> VersionRange:
    return SpecifierSet(spec, prereleases=prereleases).to_range()


def members(r: VersionRange, candidates: list[str]) -> list[str]:
    return [candidate for candidate in candidates if candidate in r]


def test_intersection_union_difference_of_overlapping_ranges() -> None:
    a = vr(">=1.0,<2.0")
    b = vr(">=1.5,<3.0")
    candidates = ["0.9", "1.0", "1.4", "1.5", "1.9", "2.0", "2.9", "3.0"]
    assert a.intersection(b) == vr(">=1.5,<2.0")
    assert members(a.intersection(b), candidates) == ["1.5", "1.9"]
    assert a.union(b) == vr(">=1.0,<3.0")
    assert members(a.union(b), candidates) == ["1.0", "1.4", "1.5", "1.9", "2.0", "2.9"]
    assert repr(a.difference(b)) == "<VersionRange '[1.0, 1.5)'>"
    assert members(a.difference(b), candidates) == ["1.0", "1.4"]
    assert members(b.difference(a), candidates) == ["2.0", "2.9"]


def test_operators_give_what_the_methods_give() -> None:
    a = vr(">=1.0,<2.0")
    b = vr(">=1.5,<3.0")
    assert a & b == a.intersection(b)
    assert a | b == a.union(b)
    assert a - b == a.difference(b)
    assert ~a == a.complement()
    assert a - b != b - a
    assert a & b == b & a
    assert a | b == b | a


def test_complement_and_double_complement() -> None:
    a = vr(">=1.0,<2.0")
    assert repr(~a) == "<VersionRange '(-inf, 1.0) | [2.0.dev0, +inf)'>"
    assert members(~a, ["0.5", "1.0", "1.5", "2.0", "3.0"]) == ["0.5", "2.0", "3.0"]
    assert ~~a == a
    assert (a & ~a).is_empty
    assert a | ~a == VersionRange.full(admit_arbitrary=False)


def test_union_merges_touching_ranges_and_keeps_separate_ones() -> None:
    low = VersionRange.from_bounds("1.0", "2.0")
    high = VersionRange.from_bounds("2.0", "3.0", include_lower=False)
    assert low | high == VersionRange.from_bounds("1.0", "3.0")
    # With the shared endpoint excluded on both sides the two stay apart.
    open_low = VersionRange.from_bounds("1.0", "2.0", include_upper=False)
    assert repr(open_low | high) == "<VersionRange '[1.0, 2.0) | (2.0, 3.0]'>"
    assert "2.0" not in (open_low | high)
    apart = vr(">=1.0,<2.0") | vr(">=3.0,<4.0")
    assert repr(apart) == "<VersionRange '[1.0, 2.0.dev0) | [3.0, 4.0.dev0)'>"
    assert members(apart, ["1.5", "2.5", "3.5", "4.0"]) == ["1.5", "3.5"]
    assert apart.to_specifier_set() is None


def test_identities_with_empty_and_itself() -> None:
    a = vr(">=1.0,<2.0")
    empty = VersionRange.empty()
    assert a | empty == a
    assert a & empty == empty
    assert a - empty == a
    assert a - a == empty
    assert a & a == a
    assert a | a == a
    assert (a - vr(">=1.5")) | (a & vr(">=1.5")) == a


def test_disjoint_ranges_intersect_to_empty() -> None:
    low = vr("<1.0")
    high = vr(">=2.0")
    assert (low & high).is_empty
    assert low.is_disjoint(high) is True
    assert low - high == low


@pytest.mark.parametrize(
    "combine",
    [
        lambda a, b: a.intersection(b),
        lambda a, b: a.union(b),
        lambda a, b: a.difference(b),
        lambda a, b: a.is_subset(b),
        lambda a, b: a.is_superset(b),
        lambda a, b: a.is_disjoint(b),
        lambda a, b: a.relation(b),
        lambda a, b: a & b,
        lambda a, b: a | b,
        lambda a, b: a - b,
    ],
)
def test_operands_with_different_policies_are_refused(
    combine: Callable[[VersionRange, VersionRange], object],
) -> None:
    default = vr(">=1.0,<2.0")
    excluding = vr(">=1.0", prereleases=False)
    with pytest.raises(ValueError, match="different pre-release policies") as caught:
        combine(default, excluding)
    assert str(caught.value) == MISMATCH


def test_policy_mismatch_names_both_policies_in_order() -> None:
    admitting = vr(">=1", prereleases=True)
    excluding = vr(">=1.0", prereleases=False)
    with pytest.raises(ValueError, match="True and False"):
        admitting.difference(excluding)
    with pytest.raises(ValueError, match="False and True"):
        excluding.difference(admitting)
    # Operands that share a configured policy combine and keep it.
    kept = admitting & vr("<2", prereleases=True)
    assert kept == vr(">=1,<2", prereleases=True)
    assert kept.contains("1.5a1") is True


@pytest.mark.parametrize(
    ("other", "name"),
    [
        ("x", "str"),
        (None, "NoneType"),
        (3, "int"),
        (SpecifierSet(">=1"), "SpecifierSet"),
    ],
)
def test_methods_refuse_operands_that_are_no_range(
    other: Any,  # noqa: ANN401
    name: str,
) -> None:
    a = vr(">=1.0,<2.0")
    message = f"expected VersionRange, got {name}"
    with pytest.raises(TypeError) as caught:
        a.intersection(other)
    assert str(caught.value) == message
    with pytest.raises(TypeError) as caught:
        a.union(other)
    assert str(caught.value) == message
    with pytest.raises(TypeError) as caught:
        a.difference(other)
    assert str(caught.value) == message
    with pytest.raises(TypeError) as caught:
        a.is_subset(other)
    assert str(caught.value) == message
    with pytest.raises(TypeError) as caught:
        a.is_superset(other)
    assert str(caught.value) == message
    with pytest.raises(TypeError) as caught:
        a.is_disjoint(other)
    assert str(caught.value) == message
    with pytest.raises(TypeError) as caught:
        a.relation(other)
    assert str(caught.value) == message


def test_operators_refuse_operands_that_are_no_range() -> None:
    a = vr(">=1.0,<2.0")
    other: Any = ">=1.5"
    with pytest.raises(TypeError):
        operator.and_(a, other)
    with pytest.raises(TypeError):
        operator.or_(a, other)
    with pytest.raises(TypeError):
        operator.sub(a, other)


@pytest.mark.parametrize(
    ("left", "right", "expected"),
    [
        (">=1.0,<2.0", ">=1.5,<3.0", "RangeRelation.OVERLAPPING"),
        (">=1.0,<2.0", ">=1.0,<2.0", "RangeRelation.SUBSET"),
        (">=1.0,<2.0", ">=0.5", "RangeRelation.SUBSET"),
        (">=0.5", ">=1.0,<2.0", "RangeRelation.OVERLAPPING"),
        (">=1.0,<2.0", ">=3", "RangeRelation.DISJOINT"),
        (">=1.0,<2.0", ">=2,<1", "RangeRelation.DISJOINT"),
        (">=2,<1", ">=1.0,<2.0", "RangeRelation.EMPTY"),
        (">=2,<1", ">=4,<3", "RangeRelation.EMPTY"),
    ],
)
def test_relation_agrees_with_the_predicates(
    left: str, right: str, expected: str
) -> None:
    a = vr(left)
    b = vr(right)
    relation = a.relation(b)
    assert isinstance(relation, RangeRelation)
    assert repr(relation) == expected
    assert relation.is_subset is a.is_subset(b)
    assert relation.is_disjoint is a.is_disjoint(b)
    assert b.is_superset(a) is relation.is_subset


def test_relation_of_a_range_with_itself() -> None:
    a = vr(">=1.0,<2.0")
    empty = VersionRange.empty()
    assert a.relation(a) == RangeRelation.SUBSET
    assert empty.relation(empty) == RangeRelation.EMPTY


def test_subset_superset_and_disjoint_predicates() -> None:
    outer = vr(">=1.0,<2.0")
    inner = vr(">=1.5,<1.8")
    assert inner.is_subset(outer) is True
    assert outer.is_subset(inner) is False
    assert outer.is_superset(inner) is True
    assert inner.is_superset(outer) is False
    assert VersionRange.empty().is_subset(outer) is True
    assert outer.is_superset(VersionRange.empty()) is True
    assert outer.is_disjoint(vr(">=2.0,<3.0")) is True
    assert outer.is_disjoint(vr(">=1.5,<2.5")) is False
    assert outer.is_disjoint(VersionRange.empty()) is True


def test_literal_ranges_relate_by_their_literal() -> None:
    wat = vr("===wat")
    other = vr("===other")
    assert wat.is_disjoint(other) is True
    assert wat.is_subset(wat | other) is True
    assert (wat | other).relation(wat) == RangeRelation.OVERLAPPING
    assert wat.relation(other) == RangeRelation.DISJOINT
    assert members(wat | other, ["wat", "OTHER", "1.0", "else"]) == ["wat", "OTHER"]


def test_contains_and_in_follow_the_configured_policy() -> None:
    default = vr(">=1.0,<2.0")
    excluding = vr(">=1.0,<2.0", prereleases=False)
    assert default.contains("1.5") is True
    assert default.contains("2.0") is False
    assert default.contains(Version("1.5a1")) is True
    assert default.contains("1.5a1", prereleases=False) is False
    assert excluding.contains("1.5a1") is False
    assert excluding.contains("1.5a1", prereleases=True) is True
    assert excluding.contains("1.5a1", installed=True) is True
    assert excluding.contains("3.0a1", installed=True) is False
    assert ("1.5a1" in default) is True
    assert ("1.5a1" in excluding) is False
    assert (Version("1.5") in excluding) is True


def test_contains_unparsable_strings_and_wrong_types() -> None:
    r = vr(">=1.0,<2.0")
    assert r.contains("wat") is False
    assert vr("===wat").contains("WAT") is True
    assert vr("===wat").contains("1.0") is False
    number: Any = 1
    nothing: Any = None
    with pytest.raises(TypeError) as caught:
        r.contains(number)
    assert str(caught.value) == (
        "VersionRange.contains() expected str or Version, got int"
    )
    with pytest.raises(TypeError) as caught:
        assert nothing in r
    assert str(caught.value) == (
        "VersionRange.contains() expected str or Version, got NoneType"
    )


def test_filter_buffers_prereleases_until_no_final_matches() -> None:
    r = vr(">=1.0,<2.0")
    mixed = ["0.9", "1.5", "1.6a1", "2.0", Version("1.7")]
    assert list(r.filter(mixed)) == ["1.5", Version("1.7")]
    assert list(r.filter(["0.9", "1.6a1", "2.0"])) == ["1.6a1"]
    assert list(r.filter(mixed, prereleases=True)) == ["1.5", "1.6a1", Version("1.7")]
    assert list(r.filter(["1.6a1"], prereleases=False)) == []
    assert list(r.filter([])) == []
    assert list(r.filter(["junk", "1.5"])) == ["1.5"]
    assert list(VersionRange.empty().filter(["1.0", "junk"])) == []


def test_filter_with_key_and_literals() -> None:
    r = vr(">=1.0,<2.0")
    items = [("a", "1.5"), ("b", "2.5"), ("c", "1.0")]
    assert list(r.filter(items, key=lambda item: item[1])) == [
        ("a", "1.5"),
        ("c", "1.0"),
    ]
    assert list(vr("===wat").filter(["WAT", "1.0", "wat"])) == ["WAT", "wat"]
    excluding = vr(">=1.0,<2.0", prereleases=False)
    assert list(excluding.filter(["1.5a1"])) == []
    assert list(excluding.filter(["1.5a1"], prereleases=True)) == ["1.5a1"]


def test_snap_bounds_narrows_to_the_supplied_versions() -> None:
    r = vr(">=1.0,<2.0")
    snapped = r.snap_bounds(["1.2", "1.4", "1.8", "3.0", "0.5"])
    assert snapped == VersionRange.from_bounds("1.2", "1.8")
    candidates = ["1.0", "1.2", "1.5", "1.8", "1.9"]
    assert members(snapped, candidates) == ["1.2", "1.5", "1.8"]
    assert snapped.is_subset(r) is True
    # Order and repetition of the same call do not matter.
    assert r.snap_bounds([Version("1.8"), "1.2"]) == snapped
    assert snapped.snap_bounds(["1.2", "1.4", "1.8", "3.0", "0.5"]) == snapped
    assert r.snap_bounds(["1.5"]) == VersionRange.singleton("1.5")


def test_snap_bounds_leaves_unbounded_ends_and_unmatched_intervals() -> None:
    r = vr(">=1.0,<2.0")
    assert r.snap_bounds(["0.5", "3.0"]) == r
    assert r.snap_bounds([]) == r
    assert vr(">=1.0").snap_bounds(["1.2", "1.4"]) == VersionRange.from_bounds("1.2")
    assert repr(vr("<2.0").snap_bounds(["1.2", "1.4"])) == (
        "<VersionRange '(-inf, 1.4]'>"
    )
    assert VersionRange.full().snap_bounds(["1.2"]) == VersionRange.full()
    assert VersionRange.empty().snap_bounds(["1.0"]) == VersionRange.empty()
    two = (r | vr(">=3.0,<4.0")).snap_bounds(["1.1", "1.9", "3.5", "5.0"])
    assert repr(two) == "<VersionRange '[1.1, 1.9] | [3.5, 3.5]'>"
    kept = vr(">=1.0,<2.0", prereleases=False).snap_bounds(["1.2", "1.8"])
    assert kept == VersionRange.from_bounds("1.2", "1.8", prereleases=False)


def test_snap_bounds_rejects_an_invalid_version_whatever_the_range() -> None:
    with pytest.raises(InvalidVersion):
        vr(">=1.0,<2.0").snap_bounds(["1.2", "junk"])
    with pytest.raises(InvalidVersion):
        VersionRange.empty().snap_bounds(["junk"])


@pytest.mark.parametrize(
    ("spec", "expected"),
    [
        (">=1.0,<2.0", "<2.0,>=1.0"),
        ("==1.0", "==1.0"),
        ("!=1.5", "!=1.5"),
        ("~=1.4.2", "<1.5,>=1.4.2"),
        ("==1.2.*", "==1.2.*"),
        (">1.0", ">1.0"),
        ("<=1.0", "<=1.0"),
        ("===wat", "===wat"),
        (">=1.0a1", ">=1.0a1"),
        ("!=1.2.*", "!=1.2.*"),
        ("", ""),
        (">=2.0,<1.0", "<0"),
    ],
)
def test_to_specifier_set_recovers_a_spelling(spec: str, expected: str) -> None:
    recovered = vr(spec).to_specifier_set()
    assert isinstance(recovered, SpecifierSet)
    assert str(recovered) == expected


def test_to_specifier_set_of_combined_ranges() -> None:
    a = vr(">=1.0,<2.0")
    b = vr(">=1.5,<3.0")
    assert str((a & b).to_specifier_set()) == "<2.0,>=1.5"
    assert str((a | b).to_specifier_set()) == "<3.0,>=1.0"
    assert str((a - b).to_specifier_set()) == "!=1.5,<=1.5,>=1.0"
    assert (~a).to_specifier_set() is None
    assert (~VersionRange.full()).to_specifier_set() is None
    assert VersionRange.from_bounds("1.0", "2.0").to_specifier_set() is None
    assert str(VersionRange.from_bounds("1.0").to_specifier_set()) == ">=1.0"


def test_to_specifier_set_keeps_the_configured_policy() -> None:
    recovered = VersionRange.empty(prereleases=True).to_specifier_set()
    assert recovered is not None
    assert str(recovered) == "<0"
    assert recovered.prereleases is True
    assert VersionRange.full().to_specifier_set() == SpecifierSet("")
    excluding = vr(">=1.0,<2.0", prereleases=False).to_specifier_set()
    assert excluding == SpecifierSet(">=1.0,<2.0", prereleases=False)
