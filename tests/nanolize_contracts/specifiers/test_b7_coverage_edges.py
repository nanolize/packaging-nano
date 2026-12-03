"""Edge cases of the ranges that specifier sets convert to.

Each test stands for the test of the same name in
``tests/test_ranges.py::TestCoverageEdges`` and reaches its ranges the way a
user does: ``SpecifierSet(...).to_range()``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from packaging.specifiers import SpecifierSet
from packaging.version import Version

if TYPE_CHECKING:
    from packaging.ranges import VersionRange


def vr(spec: str, prereleases: bool | None = None) -> VersionRange:
    return SpecifierSet(spec, prereleases=prereleases).to_range()


def test_not_equal_local_gap() -> None:
    r = vr("!=1.0+local")
    assert Version("1.0+local") not in r
    assert Version("1.0") in r
    recovered = r.to_specifier_set()
    assert recovered is not None
    assert recovered.to_range() == r


def test_arbitrary_after_locals_dev() -> None:
    # The complement of ``!=1.0.dev0`` holds exactly that development release.
    r = ~vr("!=1.0.dev0")
    assert Version("1.0.dev0") in r
    assert Version("1.1") not in r


def test_encode_interval_undecomposable_dev0() -> None:
    # [1.2.dev0, 3.dev0) is not a clean wildcard family; it is recovered as
    # plain bounds.
    r = vr(">=1.2.dev0,<3")
    recovered = r.to_specifier_set()
    assert recovered is not None
    assert recovered.to_range() == r


def test_wildcard_chain_cross_epoch_gap() -> None:
    # Two wildcard families of different epochs have no single specifier set.
    r = vr("==1!1.*") | vr("==2!1.*")
    assert Version("1!1.5") in r
    assert Version("2!1.5") in r
    assert r.to_specifier_set() is None


def test_equal_wildcard_cross_epoch_interval() -> None:
    # A single interval spanning two epochs is not a wildcard family.
    r = vr(">=1!1.dev0,<2!1")
    recovered = r.to_specifier_set()
    assert recovered is not None
    assert recovered.to_range() == r


def test_double_complement_min_boundary() -> None:
    # ``>=0.dev0`` is the full range, so complementing twice gives back the
    # same members.
    r = vr(">=0.dev0")
    comp2 = ~~r
    for v in ["0.dev0", "0", "1.0", "2!1.0"]:
        assert (Version(v) in comp2) == (Version(v) in r)


def test_configured_false_lower_keeps_dev0() -> None:
    # Under a configured ``prereleases=False`` the recovered set still matches
    # the range when a call overrides the policy with ``prereleases=True``.
    r = ~vr("<1.5", prereleases=False)
    recovered = r.to_specifier_set()
    assert recovered is not None
    assert recovered.to_range() == r
    assert r.contains("1.5a1", prereleases=True) == recovered.contains(
        "1.5a1", prereleases=True
    )


def test_configured_false_upper_keeps_dev0() -> None:
    r = ~vr(">1.0.post1", prereleases=False)
    recovered = r.to_specifier_set()
    assert recovered is not None
    assert recovered.to_range() == r


def test_sub_minimum_union() -> None:
    # A union that touches the ``0.dev0`` floor.
    r = vr("==0.dev0") | vr(">=1.0")
    assert Version("0.dev0") in r
    assert Version("1.0") in r
    assert Version("0.5") not in r


def test_configured_false_multi_bound_roundtrip() -> None:
    r = vr(">=1.5,<3", prereleases=False)
    recovered = r.to_specifier_set()
    assert recovered is not None
    assert recovered.to_range() == r


def test_ne_floor_drops_empty_leading_interval() -> None:
    # Nothing sorts below ``0.dev0``, so ``!=0.dev0`` is everything above it.
    r = vr("!=0.dev0")
    assert Version("0.dev0") not in r
    assert Version("1.0") in r
    assert Version("0") in r


def test_complement_zero_singleton() -> None:
    r = ~vr("==0")
    assert Version("0") not in r
    assert Version("1.0") in r


def test_complement_post_boundary() -> None:
    # The end of ``==1.0`` lies directly below its first post-release.
    r = ~vr("==1.0") | vr("==1.0.post0")
    assert Version("1.0") not in r
    assert Version("1.0.post0") in r
    assert Version("2.0") in r


def test_union_after_locals_successor_merge() -> None:
    # The end of ``==1.0`` meets ``1.0.post0.dev0``: no version lies between.
    r = vr("==1.0") | vr(">=1.0.post0.dev0")
    assert Version("1.0") in r
    assert Version("1.0.post0") in r
    assert Version("0.9") not in r


def test_filter_admission_true_skips_rejected() -> None:
    r = ~vr("===1.0")
    assert list(r.filter(["1.0", "2.0"], prereleases=True)) == ["2.0"]


def test_filter_admission_two_finals() -> None:
    r = vr(">=1.0") | vr("===wat")
    assert list(r.filter(["1.5", "2.5"])) == ["1.5", "2.5"]


def test_filter_admission_prerelease_after_final() -> None:
    r = vr(">=1.0") | vr("===wat")
    assert list(r.filter(["1.5", "2.5a1"])) == ["1.5"]


def test_configured_false_le_roundtrip() -> None:
    r = vr("<=1.0", prereleases=False)
    recovered = r.to_specifier_set()
    assert recovered is not None
    assert recovered.to_range() == r
