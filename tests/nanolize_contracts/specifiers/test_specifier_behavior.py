"""Observable behavior of ``Specifier`` and ``SpecifierSet``."""

from __future__ import annotations

import pickle

import pytest

from packaging.specifiers import (
    BaseSpecifier,
    InvalidSpecifier,
    Specifier,
    SpecifierSet,
)
from packaging.version import Version


@pytest.mark.parametrize(
    ("text", "operator", "version"),
    [
        (">=1.0", ">=", "1.0"),
        (" >= 1.0 ", ">=", "1.0"),
        ("==1.0.*", "==", "1.0.*"),
        ("==1.0+local", "==", "1.0+local"),
        ("=== foo", "===", "foo"),
        ("<1.0-1", "<", "1.0-1"),
        ("== 1.0.RC1", "==", "1.0.RC1"),
        ("~=1.0.dev1", "~=", "1.0.dev1"),
        (">2", ">", "2"),
    ],
)
def test_specifier_parses_operator_and_version(
    text: str, operator: str, version: str
) -> None:
    spec = Specifier(text)
    assert spec.operator == operator
    assert spec.version == version
    assert str(spec) == operator + version
    assert repr(spec) == f"<Specifier({operator + version!r})>"


@pytest.mark.parametrize(
    "text",
    [
        "",
        " ",
        "lolwat",
        "1.0",
        "~=1",
        ">=1.0.*",
        "==1.0a1.*",
        ">=1.0+local",
        "===",
        "===a b",
        "!=1.0.post1.*",
    ],
)
def test_specifier_rejects_invalid_text(text: str) -> None:
    with pytest.raises(InvalidSpecifier) as info:
        Specifier(text)
    assert str(info.value) == f"Invalid specifier: {text!r}"
    assert isinstance(info.value, ValueError)


def test_specifier_default_argument_is_invalid() -> None:
    with pytest.raises(InvalidSpecifier):
        Specifier()


def test_specifier_repr_shows_explicit_prereleases() -> None:
    assert repr(Specifier(">=1.0", prereleases=True)) == (
        "<Specifier('>=1.0', prereleases=True)>"
    )
    assert repr(Specifier(">=1.0", prereleases=False)) == (
        "<Specifier('>=1.0', prereleases=False)>"
    )
    assert str(Specifier(">=1.0", prereleases=False)) == ">=1.0"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (">=1.0", False),
        (">=1.0a1", True),
        ("!=1.0a1", False),
        ("==1.0.*", False),
        ("===foo", None),
        ("===1.0a1", True),
        ("<1.0.dev1", True),
        ("~=1.0rc1", True),
        (">1.0.post1", False),
    ],
)
def test_specifier_prereleases_autodetected(text: str, expected: bool | None) -> None:
    assert Specifier(text).prereleases is expected
    assert Specifier(text, prereleases=True).prereleases is True
    assert Specifier(text, prereleases=False).prereleases is False


def test_specifier_contains_and_in_operator() -> None:
    spec = Specifier(">=1.2.3")
    assert spec.contains("1.2.3") is True
    assert spec.contains(Version("1.2.3")) is True
    assert spec.contains("1.0.0") is False
    assert spec.contains("1.3.0a1") is True
    assert spec.contains("junk") is False
    assert "1.2.3" in spec
    assert Version("1.2.3") in spec
    assert "1.0.0" not in spec
    assert "1.3.0a1" in spec


def test_specifier_contains_prerelease_overrides() -> None:
    assert Specifier(">=1.2.3", prereleases=False).contains("1.3.0a1") is False
    assert "1.3.0a1" not in Specifier(">=1.2.3", prereleases=False)
    assert (
        Specifier(">=1.2.3", prereleases=False).contains("1.3.0a1", prereleases=True)
        is True
    )
    assert Specifier(">=1.2.3").contains("1.3.0a1", prereleases=False) is False
    assert (
        Specifier(">=1.2.3", prereleases=True).contains("1.3.0a1", prereleases=False)
        is False
    )


@pytest.mark.parametrize(
    ("text", "inside", "outside"),
    [
        (">=1.0", ["1.0", "1.0.post1", "2.0", "1.0+local"], ["0.9", "1.0.dev1"]),
        (">1.0", ["1.0.1", "1.1"], ["1.0", "1.0.post1", "1.0+local", "0.9"]),
        ("<=1.0", ["1.0", "1.0+local", "0.9"], ["1.0.post1", "1.1"]),
        ("<1.0", ["0.9", "0.9.post1"], ["1.0", "1.0a1", "1.0.dev1", "1.1"]),
        ("==1.0", ["1.0", "1.0.0", "1.0+local"], ["1.0.1", "1.0.post1", "1.0a1"]),
        ("==1.0+local", ["1.0+local"], ["1.0", "1.0+other"]),
        ("!=1.0", ["1.0.1", "0.9", "1.0.post1"], ["1.0", "1.0.0", "1.0+local"]),
        ("==1.0.*", ["1.0", "1.0.5", "1.0.post1", "1.0a1"], ["1.1", "0.9"]),
        ("!=1.0.*", ["1.1", "0.9"], ["1.0", "1.0.5", "1.0.post1"]),
        ("~=1.4.2", ["1.4.2", "1.4.9"], ["1.4.1", "1.5", "2.0"]),
        ("~=1.4", ["1.4", "1.9"], ["1.3", "2.0"]),
        (">=1!1.0", ["1!1.0", "2!0.1"], ["5.0", "1!0.9"]),
    ],
)
def test_specifier_operator_semantics(
    text: str, inside: list[str], outside: list[str]
) -> None:
    spec = Specifier(text, prereleases=True)
    assert [v for v in inside if spec.contains(v)] == inside
    assert [v for v in outside if spec.contains(v)] == []
    # A second pass over the same object gives the same answers.
    assert [v for v in inside if v in spec] == inside
    assert [v for v in outside if v in spec] == []
    assert list(spec.filter(inside + outside)) == inside


def test_arbitrary_equality_compares_strings_case_insensitively() -> None:
    spec = Specifier("===FooBar")
    assert spec.contains("foobar") is True
    assert spec.contains("FOOBAR") is True
    assert spec.contains("foo") is False
    assert spec.contains("1.0") is False
    one = Specifier("===1.0")
    assert one.contains("1.0") is True
    assert one.contains("1.0.0") is False
    assert one.contains(Version("1.0")) is True
    assert one.contains(Version("1.0.0")) is False
    pre = Specifier("===1.0a1")
    assert list(pre.filter(["1.0a1", "1.0A1"])) == ["1.0a1", "1.0A1"]
    assert list(pre.filter(["1.0a1", "1.0A1"], prereleases=True)) == [
        "1.0a1",
        "1.0A1",
    ]
    assert list(pre.filter(["1.0a1", "1.0A1"], prereleases=False)) == []


def test_specifier_filter() -> None:
    spec = Specifier(">=1.2.3")
    assert list(spec.filter([])) == []
    assert list(spec.filter(["1.2", "1.3", "1.5a1"])) == ["1.3"]
    assert list(spec.filter(["1.2", "1.5a1"])) == ["1.5a1"]
    assert list(spec.filter(["1.2", "1.2.3", "1.3", Version("1.4")])) == [
        "1.2.3",
        "1.3",
        Version("1.4"),
    ]
    assert list(spec.filter(["junk", "1.3"])) == ["1.3"]
    assert list(spec.filter(["1.3", "1.5a1"], prereleases=True)) == ["1.3", "1.5a1"]
    assert list(spec.filter(["1.3", "1.5a1"], prereleases=False)) == ["1.3"]
    assert list(spec.filter(["1.5a1"], prereleases=False)) == []
    items = [{"ver": "1.2"}, {"ver": "1.3"}]
    assert list(spec.filter(items, key=lambda item: item["ver"])) == [{"ver": "1.3"}]
    forced = Specifier(">=1.2.3", prereleases=True)
    assert list(forced.filter(["1.3", "1.5a1"])) == ["1.3", "1.5a1"]
    refused = Specifier(">=1.2.3", prereleases=False)
    assert list(refused.filter(["1.5a1"])) == []


def test_specifier_equality_and_hash() -> None:
    assert Specifier("==1.2.3") == Specifier("== 1.2.3.0")
    assert Specifier("==1.2.3", prereleases=False) == Specifier(
        "==1.2.3", prereleases=True
    )
    assert Specifier("==1.2.3") == "==1.2.3"
    assert Specifier("==1.2.3") != Specifier("==1.2.4")
    assert Specifier("==1.2.3") != Specifier("~=1.2.3")
    assert Specifier("==1.2.3") != "lol"
    assert Specifier("==1.2.3") != 5
    assert Specifier("~=1.0") != Specifier("~=1.0.0")
    assert hash(Specifier(">=1.0")) == hash(Specifier(">=1.0.0", prereleases=True))
    distinct = {
        Specifier(">=1.0"),
        Specifier(">=1"),
        Specifier(">= 1.0.0"),
        Specifier("~=1.0"),
        Specifier("~=1.0.0"),
    }
    assert len(distinct) == 3


def test_specifier_replace() -> None:
    spec = Specifier(">=1.0")
    assert str(spec.__replace__(operator="<")) == "<1.0"
    assert str(spec.__replace__(version="2.0")) == ">=2.0"
    assert str(spec.__replace__(operator="~=")) == "~=1.0"
    assert spec.__replace__(prereleases=True).prereleases is True
    assert spec.prereleases is False
    assert str(spec) == ">=1.0"
    assert spec.__replace__() == spec
    with pytest.raises(InvalidSpecifier) as info:
        spec.__replace__(version="1.0.*")
    assert str(info.value) == "Invalid specifier: '>=1.0.*'"


def test_specifier_state_round_trip() -> None:
    spec = Specifier(">= 1.0.0", prereleases=True)
    assert spec.__getstate__() == ((">=", "1.0.0"), True)
    assert Specifier("===foo").__getstate__() == (("===", "foo"), None)

    loaded = pickle.loads(pickle.dumps(spec))
    assert repr(loaded) == "<Specifier('>=1.0.0', prereleases=True)>"
    assert loaded.contains("1.5a1") is True

    target = Specifier(">=1.0")
    assert target.contains("0.5") is False
    target.__setstate__((("<", "2.0"), False))
    assert repr(target) == "<Specifier('<2.0', prereleases=False)>"
    assert target.contains("0.5") is True
    assert target.contains("2.5") is False
    assert target.contains("1.0a1") is False

    target.__setstate__({"_spec": ("==", "3.*"), "_prereleases": True})
    assert repr(target) == "<Specifier('==3.*', prereleases=True)>"
    assert target.contains("3.1a1") is True
    assert target.contains("0.5") is False

    target.__setstate__((None, {"_spec": ("<", "2.0"), "_prereleases": None}))
    assert repr(target) == "<Specifier('<2.0')>"


@pytest.mark.parametrize(
    "state",
    [
        "nope",
        ((">=", 1), None),
        ((">=", "1"), "x"),
        {"_spec": ("<", "2.0")},
        ((">=", "1"),),
        None,
    ],
)
def test_specifier_setstate_rejects_bad_state(state: object) -> None:
    spec = Specifier(">=1.0")
    with pytest.raises(TypeError) as info:
        spec.__setstate__(state)
    assert str(info.value) == f"Cannot restore Specifier from {state!r}"
    # The failed restore leaves the specifier as it was.
    assert str(spec) == ">=1.0"


def test_base_specifier_is_abstract() -> None:
    assert issubclass(Specifier, BaseSpecifier)
    assert issubclass(SpecifierSet, BaseSpecifier)
    assert isinstance(Specifier(">=1.0"), BaseSpecifier)
    assert isinstance(SpecifierSet(">=1.0"), BaseSpecifier)
    with pytest.raises(TypeError):
        BaseSpecifier()  # type: ignore[abstract]
