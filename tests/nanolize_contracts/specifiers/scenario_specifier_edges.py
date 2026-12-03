"""Inputs at the edges of ``Specifier`` and ``SpecifierSet``."""

from __future__ import annotations

from packaging.specifiers import Specifier, SpecifierSet
from packaging.version import Version


def scenario_specifier_with_surrounding_whitespace() -> list[str]:
    spec = Specifier("  ~= 2.2.0  ")
    return [spec.operator, spec.version, str(spec), repr(spec)]


def scenario_specifier_missing_operator() -> str:
    return repr(Specifier("2.0"))


def scenario_specifier_wildcard_with_ordered_operator() -> str:
    return repr(Specifier("<2.0.*"))


def scenario_specifier_compatible_single_segment() -> str:
    return repr(Specifier("~=1"))


def scenario_specifier_contains_local_versions() -> list[bool]:
    versions = ["1.0+local", "1.0", "1.0.post1+x", "0.9+x"]
    return [
        Specifier(text).contains(version)
        for text in ("==1.0", "!=1.0", "<=1.0", ">=1.0", ">1.0", "<1.0")
        for version in versions
    ]


def scenario_specifier_contains_prerelease_boundaries() -> list[bool]:
    versions = ["1.0.dev1", "1.0a1", "1.0rc1", "1.0", "1.0.post1.dev1", "1.0.post1"]
    return [
        Specifier(text).contains(version)
        for text in ("<1.0", ">1.0", "<1.0rc1", ">1.0a1", "==1.0.*", "~=1.0.0")
        for version in versions
    ]


def scenario_specifier_filter_prereleases_before_and_after_final() -> list[list[str]]:
    spec = Specifier(">=1.0")
    return [
        list(spec.filter(["1.1a1", "1.2", "1.3a1"])),
        list(spec.filter(["1.1a1", "1.3a1"])),
        list(spec.filter(["0.1", "1.3a1"])),
        list(spec.filter(["1.1a1", "junk", "1.2"])),
    ]


def scenario_specifier_filter_called_twice_on_one_object() -> list[list[str]]:
    spec = Specifier("!=1.5.*")
    first = list(spec.filter(["1.4", "1.5.1", "1.6", "1.6a1"]))
    second = list(spec.filter(["1.4", "1.5.1", "1.6", "1.6a1"], prereleases=True))
    return [first, second]


def scenario_arbitrary_equality_filter_mixed_items() -> list[str]:
    spec = Specifier("===1.0")
    items = ["1.0", Version("1.0"), "1.0.0", " 1.0", "v1.0"]
    return [repr(item) for item in spec.filter(items)]


def scenario_specifier_equals_string_with_other_spelling() -> list[bool]:
    spec = Specifier("==1.0.0")
    return [spec == "==1", spec == " == 1.0 ", spec == "===1.0.0", spec == "==1.0.*"]


def scenario_specifier_setstate_then_repr_and_contains() -> list[str]:
    spec = Specifier(">=1.0", prereleases=True)
    before = [repr(spec), repr(spec.contains("5.0a1"))]
    spec.__setstate__((("===", "5.0a1"), False))
    return [*before, repr(spec), repr(spec.contains("5.0a1")), repr(spec.prereleases)]


def scenario_specifier_setstate_with_three_item_tuple() -> None:
    Specifier(">=1.0").__setstate__(((">=", "2.0"), None, None))


def scenario_set_duplicates_and_spacing() -> list[str]:
    ss = SpecifierSet(" <2 ,>= 1.0,<2,, !=1.5 ")
    return [str(ss), repr(ss), repr(len(ss)), repr([str(s) for s in ss])]


def scenario_set_len_and_iter_after_str() -> list[str]:
    ss = SpecifierSet(">=1.0,<2,>=1.0")
    before = [repr(len(ss)), repr([str(s) for s in ss])]
    text = str(ss)
    return [*before, text, repr(len(ss)), repr([str(s) for s in ss])]


def scenario_set_invalid_member() -> str:
    return repr(SpecifierSet(">=1.0,<=2.0.*"))


def scenario_set_contains_arbitrary_with_bounds() -> list[bool]:
    ss = SpecifierSet("===1.0,>=0.5")
    return [
        ss.contains("1.0"),
        ss.contains("1.0.0"),
        ss.contains(Version("1.0")),
        ss.contains("wat"),
        SpecifierSet("===wat").contains("WAT"),
        SpecifierSet("===1.0a1", prereleases=False).contains("1.0a1"),
    ]


def scenario_set_contains_installed_prerelease() -> list[bool]:
    ss = SpecifierSet(">=1.0", prereleases=False)
    return [
        ss.contains("1.5a1"),
        ss.contains("1.5a1", installed=True),
        ss.contains("1.5a1", prereleases=False, installed=True),
        ss.contains("1.5", installed=True),
        ss.contains("0.5a1", installed=True),
    ]


def scenario_set_filter_mixed_ranges() -> list[list[str]]:
    ss = SpecifierSet(">=1.0,!=1.5,<3.0")
    versions = ["0.9", "1.0", "1.5", "1.5+local", "1.5.post1", "2.9", "3.0a1", "3.0"]
    return [
        list(ss.filter(versions)),
        list(ss.filter(versions, prereleases=True)),
        list(ss.filter(["2.0a1", "2.5b1"])),
        list(ss.filter(["2.0a1", "2.5b1"], prereleases=False)),
    ]


def scenario_set_and_keeps_duplicates_until_str() -> list[str]:
    combined = SpecifierSet(">=1.0") & SpecifierSet(">=1.0,<2")
    return [repr(len(combined)), str(combined), repr(len(combined)), repr(combined)]


def scenario_set_and_with_invalid_string() -> str:
    return repr(SpecifierSet(">=1.0") & "nonsense")


def scenario_set_and_with_conflicting_overrides() -> str:
    left = SpecifierSet(">=1.0", prereleases=False)
    return repr(left & SpecifierSet("<2", prereleases=True))


def scenario_set_unsatisfiable_edge_sets() -> list[bool]:
    texts = [
        ">1.0,<1.0.post1",
        ">=1.0,<=1.0",
        ">1.0,<=1.0",
        "==1.0.*,!=1.0.*",
        "==1.0,!=1.0.*",
        "~=1.4.2,>=1.5",
        "<0.dev0",
        "===1.0a1,!=1.0a1",
        ">=1!0,<1",
    ]
    return [SpecifierSet(text).is_unsatisfiable() for text in texts]


def scenario_set_relations_with_different_overrides() -> bool:
    return SpecifierSet(">=1.0", prereleases=True).is_subset(SpecifierSet(">=0.5"))


def scenario_set_relations_edge_pairs() -> list[bool]:
    empty = SpecifierSet("")
    one = SpecifierSet("==1.0")
    return [
        one.is_subset(empty),
        empty.is_subset(one),
        empty.is_superset(empty),
        one.is_disjoint(SpecifierSet("!=1.0")),
        one.is_disjoint(SpecifierSet("==1.0.0")),
        SpecifierSet(">=2,<1").is_disjoint(SpecifierSet(">=2,<1")),
    ]


def scenario_set_setstate_with_legacy_dict() -> list[str]:
    ss = SpecifierSet(">=1.0")
    ss.__setstate__(
        {
            "_specs": frozenset({Specifier("<3"), Specifier(">=2")}),
            "_prereleases": True,
        }
    )
    return [repr(ss), repr(len(ss)), repr(ss.contains("2.5a1"))]


def scenario_set_setstate_with_string_members() -> None:
    SpecifierSet(">=1.0").__setstate__(((">=2.0",), None))


def scenario_set_replace_with_iterator_of_strings() -> list[str]:
    original = SpecifierSet(">=1.0", prereleases=True)
    changed = original.__replace__(specifiers=iter(["<5", "!=4.0"]))
    return [repr(changed), repr(original)]
