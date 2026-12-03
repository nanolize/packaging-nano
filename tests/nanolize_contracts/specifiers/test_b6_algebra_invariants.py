# This file is dual licensed under the terms of the Apache License, Version
# 2.0, and the BSD License. See the LICENSE file in the root of this repository
# for complete details.

from __future__ import annotations

from typing import TYPE_CHECKING

from packaging.specifiers import SpecifierSet
from packaging.version import Version

if TYPE_CHECKING:
    from packaging.ranges import VersionRange

# Boundary-sensitive specs and versions exercising the union / complement /
# empty-check / encoder edge branches deterministically.
GRID_SPECS = [
    "",
    ">=1.0,<2.0",
    "!=1.5",
    "~=1.4.2",
    "==1.*",
    "==2.*",
    "==2.0.*",
    "==1.2.*",
    "==1.2.3.*",
    "!=1.0",
    "!=1.5.*",
    ">1.0.post1",
    "<=1.0.post2",
    "==1.0+local",
    "!=1.0+local",
    ">=1.0a1",
    "<1.0rc1",
    "==2!1.0",
    ">=2!1.0",
    "<2!1.0",
    ">=1.0.dev0",
    "!=1.0.dev0",
    "==1.0.dev0",
    "!=1.0a1",
    "<1.0",
    ">1.0",
    "===wat",
    "===1.0",
]

GRID_VERSIONS = [
    "0.dev0",
    "0",
    "1.0.dev0",
    "1.0a1",
    "1.0rc1",
    "1.0",
    "1.0+local",
    "1.0.post0",
    "1.0.post1",
    "1.0.post2",
    "1.0.1",
    "1.2",
    "1.2.3",
    "1.4.2",
    "1.4.9",
    "1.5",
    "1.5.1",
    "1.6",
    "2.0.dev0",
    "2.0",
    "2!1.0",
    "3.0",
]


def grid_ranges() -> list[VersionRange]:
    # Built inside each test (not at import time) so that every test calls
    # ``SpecifierSet`` and ``SpecifierSet.to_range`` itself.
    return [SpecifierSet(s).to_range() for s in GRID_SPECS]


def grid_version_objs() -> list[Version]:
    return [Version(v) for v in GRID_VERSIONS]


def same_versions(a: VersionRange, b: VersionRange) -> bool:
    return all((v in a) == (v in b) for v in grid_version_objs())


class TestAlgebraInvariants:
    """Membership invariants over an exhaustive small grid.

    Every range here is autodetect (configured policy None), so ``contains``
    on a :class:`Version` reduces to pure bounds membership and the set-algebra
    identities hold exactly.
    """

    def test_complement_is_negation(self) -> None:
        versions = grid_version_objs()
        for r in grid_ranges():
            comp = ~r
            for v in versions:
                assert (v in comp) == (v not in r), (r, v)

    def test_double_complement_matches(self) -> None:
        # ``~~r`` matches the same versions as ``r``. It is structurally equal
        # for canonical ranges; the degenerate ``>=0.dev0`` canonicalizes to
        # the full range, which is version-equivalent.
        for r in grid_ranges():
            assert same_versions(~~r, r), r

    def test_intersection_is_and(self) -> None:
        versions = grid_version_objs()
        grid = grid_ranges()
        for a in grid:
            for b in grid:
                ab = a & b
                for v in versions:
                    assert (v in ab) == ((v in a) and (v in b)), (a, b, v)

    def test_union_is_or(self) -> None:
        versions = grid_version_objs()
        grid = grid_ranges()
        for a in grid:
            for b in grid:
                ab = a | b
                for v in versions:
                    assert (v in ab) == ((v in a) or (v in b)), (a, b, v)

    def test_to_specifier_set_roundtrips(self) -> None:
        for r in grid_ranges():
            recovered = r.to_specifier_set()
            if recovered is not None:
                assert same_versions(recovered.to_range(), r), r

    def test_complement_to_specifier_set_roundtrips(self) -> None:
        for r in grid_ranges():
            comp = ~r
            recovered = comp.to_specifier_set()
            if recovered is not None:
                assert same_versions(recovered.to_range(), comp), comp

    def test_union_to_specifier_set_roundtrips(self) -> None:
        grid = grid_ranges()
        for a in grid:
            for b in grid:
                ab = a | b
                recovered = ab.to_specifier_set()
                if recovered is not None:
                    assert same_versions(recovered.to_range(), ab), ab
