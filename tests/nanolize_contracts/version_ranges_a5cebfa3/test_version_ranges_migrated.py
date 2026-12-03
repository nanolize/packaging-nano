# ruff: noqa: INP001
from __future__ import annotations

import pytest

from packaging.ranges import RangeRelation, VersionRange
from packaging.version import InvalidVersion, Version


class TestConstruction:
    def test_cannot_construct_directly(self) -> None:
        with pytest.raises(TypeError, match="cannot create"):
            VersionRange()

    def test_full(self) -> None:
        r = VersionRange.full()
        assert Version("1.0") in r
        assert "wat" in r
        assert not r.is_empty

    def test_full_no_arbitrary(self) -> None:
        r = VersionRange.full(admit_arbitrary=False)
        assert Version("1.0") in r
        assert "wat" not in r

    def test_empty(self) -> None:
        r = VersionRange.empty()
        assert r.is_empty
        assert Version("1.0") not in r
        assert "wat" not in r

    def test_empty_with_prereleases(self) -> None:
        r = VersionRange.empty(prereleases=True)
        assert r.is_empty
        # The configured policy is shown by the repr and is part of equality.
        assert repr(r) == "<VersionRange '(empty)' pre=True>"
        assert r == VersionRange.empty(prereleases=True)
        assert r != VersionRange.empty()
        assert r != VersionRange.empty(prereleases=False)

    def test_full_with_prereleases(self) -> None:
        r = VersionRange.full(prereleases=False)
        assert repr(r) == "<VersionRange '(-inf, +inf)' arbitrary pre=False>"
        assert r == VersionRange.full(prereleases=False)
        assert r != VersionRange.full()
        assert r != VersionRange.full(prereleases=True)

    def test_singleton(self) -> None:
        r = VersionRange.singleton("1.2.3")
        assert Version("1.2.3") in r
        assert Version("1.2.4") not in r

    def test_singleton_accepts_version(self) -> None:
        assert Version("1.0") in VersionRange.singleton(Version("1.0"))

    def test_singleton_with_prereleases(self) -> None:
        r = VersionRange.singleton("1.0", prereleases=True)
        assert repr(r) == "<VersionRange '[1.0, 1.0]' pre=True>"
        assert r == VersionRange.singleton("1.0", prereleases=True)
        assert r != VersionRange.singleton("1.0")
        assert r != VersionRange.singleton("1.0", prereleases=False)

    def test_singleton_invalid(self) -> None:
        with pytest.raises(InvalidVersion):
            VersionRange.singleton("not a version")

    def test_singleton_floor_is_canonical_and_strict(self) -> None:
        # ``0.dev0`` is the minimum version, so the strict singleton collapses
        # its floor to the one canonical form ``(-inf, 0.dev0]`` while keeping
        # strict-equality semantics (locals and higher versions excluded).
        r = VersionRange.singleton("0.dev0")
        assert Version("0.dev0") in r
        assert Version("0.dev0+local") not in r
        assert Version("0") not in r
        # Floor collapsed: the lower bound is unbounded (-inf), not [0.dev0.
        assert repr(r) == "<VersionRange '(-inf, 0.dev0]'>"

    def test_singleton_above_floor_stays_strict(self) -> None:
        # ``0`` sorts above ``0.dev0`` (the floor), so its singleton must not
        # collapse: ``(-inf, 0]`` would wrongly admit ``0.dev0``.
        r = VersionRange.singleton("0")
        assert Version("0.dev0") not in r
        assert Version("0") in r


class TestSetAlgebra:
    def test_union(self) -> None:
        u = VersionRange.singleton("1.0") | VersionRange.singleton("2.0")
        assert Version("1.0") in u
        assert Version("2.0") in u
        assert Version("1.5") not in u
        assert VersionRange.singleton("1.0").union(VersionRange.singleton("2.0")) == u

    def test_complement_full_is_empty(self) -> None:
        assert (~VersionRange.full(admit_arbitrary=False)).is_empty

    def test_floor_singleton_obeys_structural_laws(self) -> None:
        s = VersionRange.singleton("0.dev0")
        assert s.complement().complement() == s
        assert s.union(s.complement()) == VersionRange.full(admit_arbitrary=False)
        assert s.union(s) == s

    def test_union_full_collapses(self) -> None:
        # ``r | full()`` collapses to the canonical universal range.
        r = VersionRange.singleton("1.0")
        collapsed = r | VersionRange.full()
        assert collapsed == VersionRange.full()

    def test_union_full_keeps_explicit_policy(self) -> None:
        r = VersionRange.singleton("1.0", prereleases=True)
        collapsed = r | VersionRange.full(prereleases=True)
        assert repr(collapsed) == "<VersionRange '(-inf, +inf)' arbitrary pre=True>"
        assert collapsed == VersionRange.full(prereleases=True)
        assert collapsed != VersionRange.full()

    def test_empty_does_not_revive_arbitrary_admission(self) -> None:
        # ``~full()`` is empty yet keeps an inert arbitrary flag so that
        # ``~~full() == full()``. That flag must not revive and admit arbitrary
        # strings once a later operation widens the bounds back to full.
        full = VersionRange.full()
        plain = VersionRange.full(admit_arbitrary=False)
        assert ~~full == full  # the inert flag round-trips through complement
        assert (full & ~full) == VersionRange.empty()
        # The empty operand must not revive the flag from either side of a union,
        # nor through a difference that later complements back to full bounds.
        assert not (~full | plain).contains("wat")
        assert not (plain | ~full).contains("wat")
        assert (full & ~full) - full == VersionRange.empty()
        assert not (full - plain).complement().contains("wat")

    def test_difference_by_empty_keeps_arbitrary_admission(self) -> None:
        # Subtracting an empty range preserves arbitrary-string admission.
        full = VersionRange.full()
        assert (full - ~full) == full
        assert (full - ~full).contains("wat")

    def test_union_of_empty_ranges_keeps_arbitrary_flag(self) -> None:
        # A union whose result stays empty-bounds has no widening to revive
        # admission through, so ``~full()`` keeps its inert flag and union is
        # idempotent. Intersection always drops the flag at empty bounds, so
        # neither ``r & r`` nor ``r & full()`` is ``r``.
        r = ~VersionRange.full()
        assert r | r == r
        assert r | VersionRange.empty() == r
        assert (~(r | r)).contains("wat")
        assert r & r == VersionRange.empty()
        assert r & VersionRange.full() == VersionRange.empty()

    def test_difference_with_empty_preserves_arbitrary(self) -> None:
        # ``a - empty`` must round-trip the full range.
        full = VersionRange.full()
        assert (full - VersionRange.empty()) == full
        assert "wat" in (full - VersionRange.empty())


class TestPrereleaseRegion:
    def test_difference_by_empty_preserves_empty_self(self) -> None:
        # ``a - empty()`` returns a unchanged even when a is itself empty but
        # carries provenance: ``~full()`` keeps its arbitrary flag for involution,
        # so subtracting a nothing-admitting set must not drop it.
        nf = ~VersionRange.full()
        assert (nf - VersionRange.empty()) == nf
        assert (nf - nf) == nf  # ~full() admits nothing, so this is a no-op too


class TestSetRelations:
    def test_subset_arbitrary_admission(self) -> None:
        # ``full()`` admits non-version strings, which no bounds cover, so it
        # is not a subset of the version-only full range.
        full = VersionRange.full()
        plain = VersionRange.full(admit_arbitrary=False)
        assert not full.is_subset(plain)
        assert plain.is_subset(full)
        assert full.is_subset(full)
        assert full.is_superset(plain)
        assert not plain.is_superset(full)


class TestRangeRelation:
    def test_members_partition_the_flag_space(self) -> None:
        flags = {(rel.is_subset, rel.is_disjoint) for rel in RangeRelation}
        assert flags == {(True, True), (True, False), (False, True), (False, False)}

    @pytest.mark.parametrize(
        ("relation", "is_subset", "is_disjoint"),
        [
            (RangeRelation.EMPTY, True, True),
            (RangeRelation.SUBSET, True, False),
            (RangeRelation.DISJOINT, False, True),
            (RangeRelation.OVERLAPPING, False, False),
        ],
    )
    def test_flags(
        self, relation: RangeRelation, is_subset: bool, is_disjoint: bool
    ) -> None:
        assert relation.is_subset is is_subset
        assert relation.is_disjoint is is_disjoint

    def test_repr_is_the_qualified_member_name(self) -> None:
        assert repr(RangeRelation.SUBSET) == "RangeRelation.SUBSET"


class TestRelation:
    def test_arbitrary_admission_is_one_way(self) -> None:
        # ``full()`` admits non-version strings that the versions-only full
        # range does not, matching what is_subset already documents.
        full = VersionRange.full()
        versions_only = VersionRange.full(admit_arbitrary=False)
        assert full.relation(versions_only) is RangeRelation.OVERLAPPING
        assert versions_only.relation(full) is RangeRelation.SUBSET
        assert full.relation(full) is RangeRelation.SUBSET

    def test_empty_describes_self_not_other(self) -> None:
        empty = VersionRange.empty()
        assert empty.relation(VersionRange.full()) is RangeRelation.EMPTY
        assert VersionRange.full().relation(empty) is RangeRelation.DISJOINT


class TestFilter:
    @pytest.mark.parametrize(
        ("final", "pre"),
        [("1.3", "1.5a1"), (Version("1.3"), Version("1.5a1"))],
    )
    def test_filter_universal(self, final: Version | str, pre: Version | str) -> None:
        r = VersionRange.full()
        assert list(r.filter([final, pre])) == [final]
        assert list(r.filter([pre])) == [pre]
        assert list(r.filter([final, pre], prereleases=True)) == [final, pre]
        assert list(r.filter([pre], prereleases=False)) == []

    def test_filter_universal_arbitrary(self) -> None:
        assert list(VersionRange.full().filter(["junk", "1.0"])) == ["junk", "1.0"]
        assert list(VersionRange.full().filter(["junk"])) == ["junk"]


class TestContains:
    def test_contains_unparsable_full(self) -> None:
        assert VersionRange.full().contains("wat")


class TestToSpecifierSet:
    def test_full_no_arbitrary_none(self) -> None:
        # The full-range specifier ``>=0.dev0`` opts pre-releases in
        # (whole-bounds region), but this range has an empty opt-in region, so
        # no candidate round-trips.
        assert VersionRange.full(admit_arbitrary=False).to_specifier_set() is None

    def test_full_configured_false(self) -> None:
        # ">=0.dev0" (not ">=0"): the floor must stay so the recovered set still
        # admits 0.dev0 under a prereleases=True override, matching the range.
        r = VersionRange.full(admit_arbitrary=False, prereleases=False)
        assert str(r.to_specifier_set()) == ">=0.dev0"

    def test_singleton_none(self) -> None:
        assert VersionRange.singleton("1.5").to_specifier_set() is None


class TestCoverageEdges:
    def test_strict_singleton_complement_no_form(self) -> None:
        # ~singleton has an exclusive plain-version lower with no specifier form.
        comp = ~VersionRange.singleton("1.0")
        assert Version("1.0") not in comp
        assert Version("2.0") in comp
        assert comp.to_specifier_set() is None

    def test_two_singletons_complement_no_form(self) -> None:
        # ``!=1.0`` also drops local versions, so it cannot express these gaps.
        r = ~(VersionRange.singleton("1.0") | VersionRange.singleton("2.0"))
        assert Version("1.5") in r
        assert Version("1.0") not in r
        assert r.to_specifier_set() is None

    def test_complement_singleton_floor(self) -> None:
        # ~singleton(0.dev0): the empty (-inf, 0.dev0) leading gap is dropped.
        r = ~VersionRange.singleton("0.dev0")
        assert not r.is_empty
        assert Version("0.dev0") not in r
        assert Version("1.0") in r
        assert r.to_specifier_set() is None

    def test_filter_universal_false_yields_final(self) -> None:
        assert list(
            VersionRange.full().filter(["1.0", "1.5a1"], prereleases=False)
        ) == ["1.0"]

    def test_filter_universal_unparsable_after_final(self) -> None:
        assert list(VersionRange.full().filter(["1.0", "junk"])) == ["1.0", "junk"]
