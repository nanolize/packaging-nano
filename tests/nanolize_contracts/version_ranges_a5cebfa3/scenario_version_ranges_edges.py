# ruff: noqa: INP001
from __future__ import annotations

from packaging.ranges import VersionRange
from packaging.specifiers import SpecifierSet
from packaging.version import Version


def vr(spec: str, prereleases: bool | None = None) -> VersionRange:
    return SpecifierSet(spec, prereleases=prereleases).to_range()


def scenario_repr_of_greater_than_specifier() -> str:
    return repr(vr(">1.0"))


def scenario_repr_of_less_or_equal_specifier() -> str:
    return repr(vr("<=1.0"))


def scenario_repr_of_not_equal_specifier() -> str:
    return repr(vr("!=1.5"))


def scenario_repr_of_complemented_literal() -> str:
    return repr(~vr("===wat"))


def scenario_repr_of_bounds_united_with_literal() -> str:
    return repr(vr(">=1.0,<2.0") | vr("===wat"))


def scenario_repr_of_full_minus_literal() -> str:
    return repr(VersionRange.full() - vr("===wat"))


def scenario_repr_of_prerelease_region_after_union() -> str:
    return repr(vr(">=1.0a1,<2.0") | vr(">=3.0"))


def scenario_repr_of_prerelease_region_after_complement() -> str:
    return repr(~vr(">=1.0a1,<2.0"))


def scenario_singleton_of_invalid_version_string() -> str:
    return repr(VersionRange.singleton("not a version"))


def scenario_from_bounds_with_invalid_upper() -> str:
    return repr(VersionRange.from_bounds("1.0", "2.x"))


def scenario_from_bounds_epoch_bounds() -> list[bool]:
    r = VersionRange.from_bounds("1!1.0", "1!2.0", include_upper=False)
    return [v in r for v in ["99.0", "1!1.0", "1!1.5", "1!2.0", "2!0"]]


def scenario_intersection_with_true_and_none_policies() -> str:
    return repr(vr(">=1.0", prereleases=True) & vr("<2.0"))


def scenario_contains_with_a_float() -> bool:
    item: object = 1.5
    return vr(">=1.0").contains(item)  # type: ignore[arg-type]


def scenario_filter_arbitrary_strings_before_and_after_final() -> list[str]:
    return list(VersionRange.full().filter(["junk", "1.0a1", "1.0", "more"]))


def scenario_filter_only_prereleases_and_arbitrary_strings() -> list[str]:
    return list(VersionRange.full().filter(["junk", "1.0a1", "more"]))


def scenario_filter_region_prerelease_among_finals() -> list[str]:
    r = vr(">=1.0a1,<2.0") | vr(">=3.0")
    return list(r.filter(["1.0a1", "1.5", "3.5b1", "3.6", "2.5"]))


def scenario_filter_literal_prerelease_named_outright() -> list[str]:
    r = vr("===1.0a1") | vr(">=2.0")
    return list(r.filter(["1.0a1", "2.0", "2.1b1"]))


def scenario_filter_version_objects_with_prereleases_false() -> list[str]:
    r = vr(">=1.0", prereleases=True)
    versions = [Version("1.0"), Version("1.1a1"), Version("0.9")]
    return [str(v) for v in r.filter(versions, prereleases=False)]


def scenario_snap_bounds_on_complement_of_singleton() -> str:
    r = ~VersionRange.singleton("1.0")
    return repr(r.snap_bounds(["0.5", "0.8", "1.0", "1.2", "1.4"]))


def scenario_snap_bounds_with_prerelease_versions() -> str:
    return repr(vr(">=1.0,<2.0").snap_bounds(["1.1a1", "1.5", "1.9.post1"]))


def scenario_snap_bounds_keeps_literals() -> str:
    r = vr(">=1.0,<2.0") | vr("===wat")
    return repr(r.snap_bounds(["1.2", "1.3"]))


def scenario_to_specifier_set_of_many_shapes() -> list[str]:
    ranges = [
        vr(">=1.0,<2.0") - vr("==1.5"),
        vr(">=1.0") - vr("==1.5.*"),
        vr("<2.0") & vr("!=1.0"),
        vr("===wat") | vr("===other"),
        vr(">=1.0,<2.0", prereleases=False),
        VersionRange.from_bounds(None, "3.14", include_upper=False, prereleases=False),
        VersionRange.from_bounds(None, "3.14", include_upper=False),
        ~vr("==1.*"),
        ~vr("!=1.0"),
        vr(">=1.0.post1"),
        vr("<1.0a1"),
    ]
    return [repr(r.to_specifier_set()) for r in ranges]


def scenario_relations_between_assorted_ranges() -> list[str]:
    full = VersionRange.full()
    pairs = [
        (vr("==1.0"), VersionRange.singleton("1.0")),
        (VersionRange.singleton("1.0"), vr("==1.0")),
        (vr("===wat"), full),
        (full, vr("===wat")),
        (~full, full),
        (vr(">=1.0") | vr("<0.5"), vr(">=0.4,<1.2")),
        (VersionRange.singleton("1.0a1"), vr("<1.0")),
    ]
    return [repr(left.relation(right)) for left, right in pairs]


def scenario_hash_equality_of_equal_ranges() -> list[bool]:
    pairs = [
        (vr(">1.0a1"), vr(">=1.0a2.dev0")),
        (VersionRange.from_bounds("1.0", "1.0"), VersionRange.singleton("1.0")),
        (~~vr(">=1.0"), vr(">=1.0")),
        (VersionRange.full() & vr(">=1.0"), vr(">=1.0")),
    ]
    return [left == right and hash(left) == hash(right) for left, right in pairs]
