"""Observable behavior of ``SpecifierSet``."""

from __future__ import annotations

import pickle

import pytest

from packaging.specifiers import InvalidSpecifier, Specifier, SpecifierSet
from packaging.version import Version


def test_set_parses_sorts_and_deduplicates() -> None:
    ss = SpecifierSet(" >=1.0.0 , !=1.0.1 ,, >=1.0.0")
    assert len(ss) == 3
    assert [str(s) for s in ss] == [">=1.0.0", "!=1.0.1", ">=1.0.0"]
    assert str(ss) == "!=1.0.1,>=1.0.0"
    assert repr(ss) == "<SpecifierSet('!=1.0.1,>=1.0.0')>"
    assert repr(SpecifierSet(">=1.0.0,!=2.0.0", prereleases=False)) == (
        "<SpecifierSet('!=2.0.0,>=1.0.0', prereleases=False)>"
    )
    assert repr(SpecifierSet(">=1.0.0,!=2.0.0", prereleases=True)) == (
        "<SpecifierSet('!=2.0.0,>=1.0.0', prereleases=True)>"
    )


def test_empty_set() -> None:
    ss = SpecifierSet()
    assert len(ss) == 0
    assert list(ss) == []
    assert str(ss) == ""
    assert repr(ss) == "<SpecifierSet('')>"
    assert ss.prereleases is None
    assert ss.contains("1.0") is True
    assert ss.contains("1.0a1") is True
    assert ss.contains("1.0a1", prereleases=False) is False
    assert ss.is_unsatisfiable() is False
    assert list(ss.filter(["1.3", "1.5a1"])) == ["1.3"]
    assert list(ss.filter(["1.5a1"])) == ["1.5a1"]
    assert list(ss.filter(["1.3", "1.5a1"], prereleases=True)) == ["1.3", "1.5a1"]
    assert list(ss.filter([])) == []
    assert SpecifierSet(" , ") == ss


def test_set_from_iterable() -> None:
    ss = SpecifierSet([Specifier(">=1.0"), "<2.0"])
    assert str(ss) == "<2.0,>=1.0"
    assert ss == SpecifierSet(">=1.0,<2.0")
    with pytest.raises(InvalidSpecifier) as info:
        SpecifierSet([">=1.0,<2.0"])
    assert str(info.value) == "Invalid specifier: '>=1.0,<2.0'"
    with pytest.raises(InvalidSpecifier) as info:
        SpecifierSet(">=1.0,lolwat")
    assert str(info.value) == "Invalid specifier: 'lolwat'"


@pytest.mark.parametrize(
    ("text", "override", "expected"),
    [
        ("", None, None),
        (">=1.0", None, None),
        (">=1.0,<2.0a1", None, True),
        ("!=1.0a1", None, None),
        (">=1.0a1", False, False),
        (">=1.0", True, True),
        ("", True, True),
    ],
)
def test_set_prereleases(
    text: str, override: bool | None, expected: bool | None
) -> None:
    assert SpecifierSet(text, prereleases=override).prereleases is expected


def test_set_contains() -> None:
    ss = SpecifierSet(">=1.0.0,!=1.0.1")
    assert ss.contains("1.2.3") is True
    assert ss.contains(Version("1.2.3")) is True
    assert ss.contains("1.0.1") is False
    assert ss.contains("0.9") is False
    assert ss.contains("junk") is False
    assert ss.contains("1.3.0a1") is True
    assert ss.contains("1.3.0a1", prereleases=False) is False
    assert "1.2.3" in ss
    assert "1.0.1" not in ss
    assert Version("1.0.1+local") not in ss
    refusing = SpecifierSet(">=1.0.0,!=1.0.1", prereleases=False)
    assert refusing.contains("1.3.0a1") is False
    assert refusing.contains("1.3.0a1", prereleases=True) is True
    assert refusing.contains("1.3.0a1", installed=True) is True
    assert refusing.contains("0.9a1", installed=True) is False


def test_set_filter() -> None:
    ss = SpecifierSet(">=1.2.3")
    assert list(ss.filter(["1.2", "1.3", "1.5a1"])) == ["1.3"]
    assert list(ss.filter(["1.2", "1.3", Version("1.4")])) == ["1.3", Version("1.4")]
    assert list(ss.filter(["1.2", "1.5a1"])) == ["1.5a1"]
    assert list(ss.filter(["1.3", "1.5a1"], prereleases=True)) == ["1.3", "1.5a1"]
    assert list(ss.filter(["1.5a1"], prereleases=False)) == []
    items = [{"ver": "1.2"}, {"ver": "1.3"}]
    assert list(ss.filter(items, key=lambda item: item["ver"])) == [{"ver": "1.3"}]
    forced = SpecifierSet(">=1.2.3", prereleases=True)
    assert list(forced.filter(["1.3", "1.5a1"])) == ["1.3", "1.5a1"]
    arbitrary = SpecifierSet("===wat")
    assert list(arbitrary.filter(["wat", "1.0", "WAT"])) == ["wat", "WAT"]


def test_set_equality_and_hash() -> None:
    assert SpecifierSet(">=1.0.0,!=1.0.1") == SpecifierSet("!=1.0.1, >=1.0.0")
    assert SpecifierSet(">=1.0.0", prereleases=False) == SpecifierSet(
        ">=1.0.0", prereleases=True
    )
    assert SpecifierSet(">=1.0.0,!=1.0.1") == ">=1.0.0,!=1.0.1"
    assert SpecifierSet(">=1.0.0") == Specifier(">=1.0.0")
    assert SpecifierSet(">=1.0.0") != SpecifierSet(">=1.0.0,!=1.0.1")
    assert SpecifierSet(">=1.0.0") != 5
    assert SpecifierSet(">=1.0,>=1.0") == SpecifierSet(">=1.0")
    assert hash(SpecifierSet(">=1.0.0,!=1.0.1")) == hash(
        SpecifierSet("!=1.0.1,>=1.0.0,>=1.0.0")
    )
    assert len({SpecifierSet(">=1,<2"), SpecifierSet("<2,>=1"), SpecifierSet("")}) == 2


def test_set_and() -> None:
    combined = SpecifierSet(">=1.0.0,!=1.0.1") & "<=2.0.0,!=2.0.1"
    assert str(combined) == "!=1.0.1,!=2.0.1,<=2.0.0,>=1.0.0"
    assert combined == SpecifierSet(">=1.0.0,!=1.0.1") & SpecifierSet(
        "<=2.0.0,!=2.0.1"
    )
    assert combined.contains("1.5") is True
    assert combined.contains("2.0.1") is False
    left = SpecifierSet(">=1.0", prereleases=True)
    assert (left & SpecifierSet("<2.0")).prereleases is True
    assert (SpecifierSet("<2.0") & left).prereleases is True
    assert (left & SpecifierSet("<2.0", prereleases=True)).prereleases is True
    with pytest.raises(ValueError, match="True and False prerelease overrides") as info:
        left & SpecifierSet("<2.0", prereleases=False)
    assert str(info.value) == (
        "Cannot combine SpecifierSets with True and False prerelease overrides."
    )
    with pytest.raises(TypeError):
        left & 5  # type: ignore[operator]


@pytest.mark.parametrize(
    ("text", "override", "expected"),
    [
        ("", None, False),
        (">=1.0,<2.0", None, False),
        (">=2.0,<1.0", None, True),
        ("==1.0,!=1.0", None, True),
        ("===a,===b", None, True),
        ("===a,===A", None, False),
        ("===1.0,>=2.0", None, True),
        ("===wat,>=2.0", None, True),
        (">=1.0a1,<1.0", None, True),
        ("==1.0a1", None, False),
        (">=1.0a1,<1.0", False, True),
        ("==1.0a1", False, True),
        ("==1.0a1", True, False),
    ],
)
def test_set_is_unsatisfiable(
    text: str, override: bool | None, expected: bool
) -> None:
    ss = SpecifierSet(text, prereleases=override)
    assert ss.is_unsatisfiable() is expected
    # str() reorders the specifiers; the answer stays the same afterwards.
    assert str(ss) == str(SpecifierSet(text))
    assert ss.is_unsatisfiable() is expected


def test_set_relations() -> None:
    narrow = SpecifierSet(">=1.0,<2.0")
    wide = SpecifierSet(">=1.0")
    other = SpecifierSet(">=3.0")
    assert narrow.is_subset(wide) is True
    assert wide.is_subset(narrow) is False
    assert wide.is_superset(narrow) is True
    assert narrow.is_superset(wide) is False
    assert narrow.is_disjoint(other) is True
    assert narrow.is_disjoint(wide) is False
    assert narrow.is_subset(narrow) is True
    assert SpecifierSet(">=2.0,<1.0").is_subset(other) is True
    for method in (narrow.is_subset, narrow.is_superset, narrow.is_disjoint):
        with pytest.raises(TypeError) as type_info:
            method(">=1.0")  # type: ignore[arg-type]
        assert str(type_info.value) == "expected a SpecifierSet"
        with pytest.raises(ValueError, match="===") as value_info:
            method(SpecifierSet("===wat"))
        assert str(value_info.value) == "set relations do not support === specifiers"


def test_set_to_range() -> None:
    r = SpecifierSet(">=1.0,<2.0").to_range()
    assert r.contains("1.5") is True
    assert r.contains("2.0") is False
    assert r.is_empty is False
    assert SpecifierSet(">=2.0,<1.0").to_range().is_empty is True
    assert SpecifierSet("").to_range().contains("wat") is True
    assert r == SpecifierSet("<2.0,>=1.0").to_range()


def test_set_replace() -> None:
    original = SpecifierSet(">=1.0a1,<2.0", prereleases=False)
    changed = original.__replace__(specifiers="==2.0")
    assert str(changed) == "==2.0"
    assert changed.prereleases is False
    assert original.__replace__(prereleases=None).prereleases is True
    assert original.__replace__() == original
    assert str(original) == "<2.0,>=1.0a1"
    with pytest.raises(InvalidSpecifier):
        original.__replace__(specifiers=">=bad")


def test_set_state_round_trip() -> None:
    ss = SpecifierSet("<2,>=1.0", prereleases=True)
    specs, prereleases = ss.__getstate__()
    assert [str(s) for s in specs] == ["<2", ">=1.0"]
    assert prereleases is True

    loaded = pickle.loads(pickle.dumps(ss))
    assert loaded == ss
    assert repr(loaded) == "<SpecifierSet('<2,>=1.0', prereleases=True)>"

    target = SpecifierSet(">=1.0,<2.0")
    assert target.is_unsatisfiable() is False
    assert target.contains("1.5") is True
    target.__setstate__(((Specifier(">=3.0"), Specifier("<2.5")), None))
    assert str(target) == "<2.5,>=3.0"
    assert len(target) == 2
    assert target.is_unsatisfiable() is True
    assert target.contains("1.5") is False
    assert list(target.filter(["1.5", "3.5"])) == []

    target.__setstate__({"_specs": frozenset({Specifier(">=3.0")})})
    assert repr(target) == "<SpecifierSet('>=3.0')>"
    assert target.contains("3.5") is True
    assert target.is_unsatisfiable() is False


@pytest.mark.parametrize(
    "state",
    ["nope", ((">=1.0",), None), ((Specifier(">=1.0"),), "x"), None, 7],
)
def test_set_setstate_rejects_bad_state(state: object) -> None:
    ss = SpecifierSet(">=1.0")
    with pytest.raises(TypeError) as info:
        ss.__setstate__(state)
    assert str(info.value) == f"Cannot restore SpecifierSet from {state!r}"
    assert str(ss) == ">=1.0"
