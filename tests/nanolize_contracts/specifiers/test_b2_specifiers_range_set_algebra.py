# Set algebra on the ranges that specifier sets convert to: the tests of
# tests/test_ranges.py::TestSetAlgebra that need nothing but the public
# interface, with the inputs and expected values they have there.

from __future__ import annotations

import pytest

from packaging.ranges import VersionRange
from packaging.specifiers import SpecifierSet
from packaging.version import Version


def vr(spec: str, prereleases: bool | None = None) -> VersionRange:
    return SpecifierSet(spec, prereleases=prereleases).to_range()


class TestSetAlgebra:
    def test_policy_mismatch_raises(self) -> None:
        with pytest.raises(ValueError, match="different"):
            vr(">=1.0", prereleases=True) & vr("<2.0", prereleases=False)

    def test_operator_wrong_type(self) -> None:
        assert vr(">=1.0").__and__("x") is NotImplemented
        assert vr(">=1.0").__or__("x") is NotImplemented
        assert vr(">=1.0").__sub__("x") is NotImplemented

    def test_intersection_wrong_type_raises(self) -> None:
        with pytest.raises(TypeError, match="expected VersionRange"):
            vr(">=1.0").intersection("x")  # type: ignore[arg-type]

    def test_difference_wrong_type_raises(self) -> None:
        with pytest.raises(TypeError, match="expected VersionRange"):
            vr(">=1.0").difference("x")  # type: ignore[arg-type]

    def test_difference(self) -> None:
        d = vr(">=1.0") - vr(">=2.0")
        assert Version("1.5") in d
        assert Version("1.0") in d
        assert Version("2.0") not in d
        assert d == vr(">=1.0") & ~vr(">=2.0")

    def test_difference_method_matches_operator(self) -> None:
        assert vr(">=1.0").difference(vr(">=2.0")) == vr(">=1.0") - vr(">=2.0")

    def test_difference_with_empty_is_self(self) -> None:
        r = vr(">=1.0,<2.0")
        assert (r - VersionRange.empty()) == r

    def test_difference_with_full_is_empty(self) -> None:
        assert (vr(">=1.0") - VersionRange.full()).is_empty

    def test_difference_keeps_minuend_prerelease_policy(self) -> None:
        # ``>=1.0`` admits no pre-releases; subtracting a pre-release-naming
        # range must not grant pre-release admission.
        no_pre = vr(">=1.0") - vr(">=2.0b1")
        assert list(no_pre.filter(["2.0b1", "1.5a1", "1.0"])) == ["1.0"]
        # A pre-release-admitting minuend keeps admitting its pre-releases.
        keep = vr(">=2.0b1") - vr(">=3.0")
        assert list(keep.filter(["2.5", "2.0b1"])) == ["2.5", "2.0b1"]

    def test_difference_requires_matching_policy(self) -> None:
        # difference matches ``self & ~other``, which requires a shared
        # configured policy, so a mismatch raises like intersection and union.
        with pytest.raises(ValueError, match="different"):
            vr(">=1.0") - vr(">=2.0", prereleases=True)

    def test_difference_punches_hole(self) -> None:
        # Subtracting an interior range leaves two intervals.
        d = vr(">=1.0") - vr(">=2.0,<3.0")
        assert Version("1.5") in d
        assert Version("2.5") not in d
        assert Version("3.5") in d

    def test_difference_with_literals(self) -> None:
        # ``===`` literal ranges route through the literal-combining branch.
        assert Version("1.0") in (vr("===1.0") - vr("===2.0"))
        assert Version("2.0") not in (vr("===1.0") - vr("===2.0"))
        assert Version("1.0") in (vr("===1.0") - vr(">=2.0"))

    def test_difference_with_empty_preserves_literals(self) -> None:
        # A literal range minus the empty range keeps its literal.
        wat = vr("===wat")
        assert (wat - VersionRange.empty()) == wat
        assert "wat" in (wat - VersionRange.empty())

    def test_difference_excludes_only_named_literal(self) -> None:
        # full() minus a ``===`` literal keeps every version and every other
        # arbitrary string, dropping only the excluded literal.
        d = VersionRange.full() - vr("===wat")
        assert "wat" not in d
        assert "custom" in d
        assert Version("1.0") in d

    def test_difference_with_self_is_empty(self) -> None:
        # ``a - a`` is empty for arbitrary-admitting and ``===`` ranges too.
        assert (vr("===wat") - vr("===wat")).is_empty
        assert (VersionRange.full() - VersionRange.full()).is_empty

    def test_difference_minuend_with_reject_literal(self) -> None:
        # Complementing a ``===`` range leaves a reject literal on the minuend;
        # difference keeps honoring it through the literal-combining branch.
        minuend = ~vr("===1.0")
        d = minuend - vr("===2.0")
        assert Version("3.0") in d
        assert Version("1.0") not in d
        assert Version("2.0") not in d

    @pytest.mark.parametrize("prereleases", [None, False, True])
    @pytest.mark.parametrize(
        ("left", "right"),
        [
            ("<0", "!=2"),
            (">=3", "<2"),
            ("<2", ">=3"),
            (">=1,<=5", ">=2,<4"),
            (">=1,<=5", ">=2,<=5"),
            (">=1,<=5", ">=2"),
            (">=1,<=5", "<0"),
            ("!=1,!=3", "==2"),
            ("!=1,!=3", "!=2,!=4"),
            ("", ""),
            (">=1", ">1"),
            ("<=1", "<1"),
            (">1a1", "<1a2.dev0"),
            ("<=1.post0.dev0", "<=1"),
            ("==1.*", "==1.1.*"),
            ("==1+local", "==1"),
            ("!=0.dev0", "<1.dev0"),
            (">=2!1", "<2!1.post1"),
        ],
    )
    def test_difference_matches_complement_intersection(
        self, left: str, right: str, prereleases: bool | None
    ) -> None:
        first = SpecifierSet(left, prereleases=prereleases).to_range()
        second = SpecifierSet(right, prereleases=prereleases).to_range()

        assert first - second == first & ~second

    @pytest.mark.parametrize("prereleases", [None, False, True])
    def test_difference_reuses_a_spanning_exclusion(
        self, prereleases: bool | None
    ) -> None:
        first = (
            vr("==1", prereleases)
            | vr("==3", prereleases)
            | vr("==5", prereleases)
            | vr("==7", prereleases)
            | vr("==9", prereleases)
        )
        second = vr(">=2,<8", prereleases)
        expected = vr("==1", prereleases) | vr("==9", prereleases)

        assert first - second == expected

    def test_difference_preserves_arbitrary_equality(self) -> None:
        literal = SpecifierSet("===legacy").to_range()
        numeric = SpecifierSet(">=1").to_range()

        assert literal - numeric == literal
        assert (literal - literal).is_empty
        assert "legacy" in (literal | numeric) - numeric
