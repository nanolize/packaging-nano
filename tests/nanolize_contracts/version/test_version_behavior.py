"""Parsing, normalization, ordering and inspection of PEP 440 versions."""

from __future__ import annotations

import pickle
import re

import pytest

from packaging.version import (
    VERSION_PATTERN,
    InvalidVersion,
    Version,
    normalize_pre,
    parse,
)


@pytest.mark.parametrize(
    ("text", "normalized"),
    [
        ("1.0", "1.0"),
        ("0", "0"),
        (" 1.0 ", "1.0"),
        ("1.0\n", "1.0"),
        ("v1.0", "1.0"),
        ("V1.0", "1.0"),
        ("01.02.03", "1.2.3"),
        ("0!1", "1"),
        ("1!1.0", "1!1.0"),
        ("1.0-ALPHA.1", "1.0a1"),
        ("1.0a", "1.0a0"),
        ("1.0.PRE", "1.0rc0"),
        ("1.0c1", "1.0rc1"),
        ("1.0.preview2", "1.0rc2"),
        ("1.0-1", "1.0.post1"),
        ("1.0-r4", "1.0.post4"),
        ("1.0_rev_3", "1.0.post3"),
        ("1.0.post", "1.0.post0"),
        ("1.0dev", "1.0.dev0"),
        ("1.0+AbC-1_2", "1.0+abc.1.2"),
        ("1!2.3.4A5.POST6.DEV7+ZZZ", "1!2.3.4a5.post6.dev7+zzz"),
    ],
)
def test_str_and_repr_are_normalized(text: str, normalized: str) -> None:
    version = Version(text)
    assert str(version) == normalized
    assert repr(version) == f"<Version('{normalized}')>"
    parsed = parse(text)
    assert isinstance(parsed, Version)
    assert str(parsed) == normalized
    assert parsed == version


@pytest.mark.parametrize(
    "text",
    [
        "",
        " ",
        ".",
        "v",
        "1.",
        ".1",
        "1..2",
        "1!",
        "!1",
        "1.0+",
        "1.0+a+b",
        "1.0 .1",
        "1.0-",
        "1-1-1",
        "1.0a1a2",
        "1.0.post1.post2",
        "1.0dev1dev2",
        "1.0.dev1a1",
        "1.0.post1a1",
        "abc",
        "１.０",
        "1.0+é",
    ],
)
def test_invalid_strings_are_rejected(text: str) -> None:
    with pytest.raises(InvalidVersion) as from_class:
        Version(text)
    assert str(from_class.value) == f"Invalid version: {text!r}"
    assert isinstance(from_class.value, ValueError)
    with pytest.raises(InvalidVersion) as from_parse:
        parse(text)
    assert str(from_parse.value) == f"Invalid version: {text!r}"


@pytest.mark.parametrize("value", [None, 1, 1.0, b"1.0", ("1", "0")])
def test_non_strings_are_rejected(value: object) -> None:
    with pytest.raises(InvalidVersion) as info:
        Version(value)  # type: ignore[arg-type]
    assert str(info.value) == f"Invalid version: {value!r}"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "1.0",
            (0, (1, 0), None, None, None, None, "1.0", "1.0", False, False, False),
        ),
        (
            "1.0a1",
            (0, (1, 0), ("a", 1), None, None, None, "1.0a1", "1.0", True, False, False),
        ),
        (
            "1.0.dev1",
            (0, (1, 0), None, None, 1, None, "1.0.dev1", "1.0", True, False, True),
        ),
        (
            "1.0.post1",
            (0, (1, 0), None, 1, None, None, "1.0.post1", "1.0", False, True, False),
        ),
        (
            "1.0+l",
            (0, (1, 0), None, None, None, "l", "1.0", "1.0", False, False, False),
        ),
        (
            "1!0",
            (1, (0,), None, None, None, None, "1!0", "1!0", False, False, False),
        ),
        (
            "1.0a1.post2.dev3+L-4",
            (
                0,
                (1, 0),
                ("a", 1),
                2,
                3,
                "l.4",
                "1.0a1.post2.dev3",
                "1.0",
                True,
                True,
                True,
            ),
        ),
        (
            "1.0.post0.dev0",
            (0, (1, 0), None, 0, 0, None, "1.0.post0.dev0", "1.0", True, True, True),
        ),
    ],
)
def test_parts_of_a_version(text: str, expected: tuple[object, ...]) -> None:
    v = Version(text)
    assert (
        v.epoch,
        v.release,
        v.pre,
        v.post,
        v.dev,
        v.local,
        v.public,
        v.base_version,
        v.is_prerelease,
        v.is_postrelease,
        v.is_devrelease,
    ) == expected


@pytest.mark.parametrize(
    ("text", "major", "minor", "micro"),
    [
        ("0", 0, 0, 0),
        ("7", 7, 0, 0),
        ("7.8", 7, 8, 0),
        ("7.8.9", 7, 8, 9),
        ("1.2.3.4.5", 1, 2, 3),
        ("3!4.5.6rc1", 4, 5, 6),
    ],
)
def test_major_minor_micro(text: str, major: int, minor: int, micro: int) -> None:
    v = Version(text)
    assert (v.major, v.minor, v.micro) == (major, minor, micro)


ORDERED = [
    "1.0.dev0",
    "1.0a0.dev1",
    "1.0a0",
    "1.0a1",
    "1.0b0",
    "1.0rc0",
    "1.0",
    "1.0+abc",
    "1.0+abc.x",
    "1.0+abc.1",
    "1.0+abd",
    "1.0+5",
    "1.0+5.0",
    "1.0+10",
    "1.0.post0.dev0",
    "1.0.post0",
    "1.0.1",
    "1.1",
    "2",
    "1!0.1",
]


def test_total_order_of_distinct_versions() -> None:
    versions = [Version(text) for text in ORDERED]
    assert [str(v) for v in sorted(reversed(versions))] == ORDERED
    for i, left in enumerate(versions):
        for j, right in enumerate(versions):
            assert (left < right) == (i < j)
            assert (left <= right) == (i <= j)
            assert (left > right) == (i > j)
            assert (left >= right) == (i >= j)
            assert (left == right) == (i == j)
            assert (left != right) == (i != j)
    assert max(versions) == Version("1!0.1")
    assert min(versions) == Version("1.0.dev0")


@pytest.mark.parametrize(
    ("left", "right"),
    [
        ("1", "1.0.0"),
        ("1.0", "v1.0"),
        ("1.0rc1", "1.0c1"),
        ("1.0-1", "1.0.post1"),
        ("1.0+ABC", "1.0+abc"),
        ("1.0+a-b_c", "1.0+a.b.c"),
        ("0!1.0", "1"),
        ("1.0.0a1", "1alpha1"),
    ],
)
def test_equal_versions_compare_and_hash_equal(left: str, right: str) -> None:
    a, b = Version(left), Version(right)
    assert a == b
    assert not a != b
    assert a <= b
    assert a >= b
    assert not a < b
    assert not a > b
    assert hash(a) == hash(b)
    assert len({a, b}) == 1
    # A second hash, after the comparisons, gives the same number.
    assert hash(a) == hash(a)
    assert hash(Version(left)) == hash(b)


def test_comparison_with_other_types() -> None:
    v = Version("1.0")
    assert (v == "1.0") is False
    assert (v != "1.0") is True
    assert (v == 1) is False
    for other in ("1.0", 1, None, (1, 0)):
        with pytest.raises(TypeError):
            v < other  # type: ignore[operator]  # noqa: B015
        with pytest.raises(TypeError):
            v <= other  # type: ignore[operator]  # noqa: B015
        with pytest.raises(TypeError):
            v > other  # type: ignore[operator]  # noqa: B015
        with pytest.raises(TypeError):
            v >= other  # type: ignore[operator]  # noqa: B015


@pytest.mark.parametrize(
    ("letter", "expected"),
    [
        ("alpha", "a"),
        ("ALPHA", "a"),
        ("a", "a"),
        ("beta", "b"),
        ("B", "b"),
        ("c", "rc"),
        ("pre", "rc"),
        ("Preview", "rc"),
        ("rc", "rc"),
        ("RC", "rc"),
        ("rev", "post"),
        ("r", "post"),
        ("post", "post"),
        ("dev", "dev"),
        ("X", "x"),
        ("", ""),
    ],
)
def test_normalize_pre(letter: str, expected: str) -> None:
    assert normalize_pre(letter) == expected


def test_normalize_pre_is_positional_only() -> None:
    with pytest.raises(TypeError):
        normalize_pre(letter="a")  # type: ignore[call-arg]


def test_version_pattern_is_unanchored_and_names_its_groups() -> None:
    assert isinstance(VERSION_PATTERN, str)
    regex = re.compile(VERSION_PATTERN, re.VERBOSE | re.IGNORECASE)
    found = regex.search("foo-1.0-py3")
    assert found is not None
    assert found.group(0) == "1.0"

    full = regex.fullmatch("1!2.3RC4.post5.dev6+Abc.7")
    assert full is not None
    assert full.groupdict() == {
        "epoch": "1",
        "release": "2.3",
        "pre": "RC4",
        "pre_l": "RC",
        "pre_n": "4",
        "post": ".post5",
        "post_n1": None,
        "post_l": "post",
        "post_n2": "5",
        "dev": ".dev6",
        "dev_l": "dev",
        "dev_n": "6",
        "local": "Abc.7",
    }

    implicit_post = regex.fullmatch("v1.0-1")
    assert implicit_post is not None
    assert implicit_post.group("release") == "1.0"
    assert implicit_post.group("post_n1") == "1"
    assert implicit_post.group("post_l") is None
    # Not anchored and without surrounding whitespace of its own.
    assert regex.fullmatch("1.0 ") is None
    assert regex.fullmatch("abc") is None
    # What the pattern matches in full is what Version accepts.
    assert str(Version("1!2.3RC4.post5.dev6+Abc.7")) == "1!2.3rc4.post5.dev6+abc.7"


@pytest.mark.parametrize(
    ("parts", "text"),
    [
        ({"release": (0,)}, "0"),
        ({"release": (1, 2, 3)}, "1.2.3"),
        ({"release": (1, 0, 0)}, "1.0.0"),
        ({"release": (1,), "epoch": 0, "post": 0, "dev": 0}, "1.post0.dev0"),
        ({"release": (1,), "pre": ("PREVIEW", 0)}, "1rc0"),
        ({"release": (1,), "pre": ("C", 2)}, "1rc2"),
        ({"release": (1,), "pre": ("alpha", 3)}, "1a3"),
        ({"release": (1,), "local": "A_b-01"}, "1+a.b.1"),
        (
            {
                "release": (2, 3, 4),
                "epoch": 1,
                "pre": ("a", 5),
                "post": 6,
                "dev": 7,
                "local": "zzz",
            },
            "1!2.3.4a5.post6.dev7+zzz",
        ),
    ],
)
def test_from_parts_builds_the_version(parts: dict[str, object], text: str) -> None:
    v = Version.from_parts(**parts)  # type: ignore[arg-type]
    assert isinstance(v, Version)
    assert str(v) == text
    assert v == Version(text)
    assert hash(v) == hash(Version(text))
    assert v.release == parts["release"]


@pytest.mark.parametrize(
    ("parts", "message"),
    [
        (
            {"release": ()},
            "release must be a non-empty tuple of non-negative integers, got ()",
        ),
        (
            {"release": [1, 2]},
            "release must be a non-empty tuple of non-negative integers, got [1, 2]",
        ),
        (
            {"release": (1, -1)},
            "release must be a non-empty tuple of non-negative integers, got (1, -1)",
        ),
        (
            {"release": ("1",)},
            "release must be a non-empty tuple of non-negative integers, got ('1',)",
        ),
        (
            {"release": (1,), "epoch": -1},
            "epoch must be non-negative integer, got -1",
        ),
        (
            {"release": (1,), "epoch": "1"},
            "epoch must be non-negative integer, got 1",
        ),
        (
            {"release": (1,), "pre": ("x", 1)},
            "pre must be a tuple of ('a'|'b'|'rc', non-negative int), got ('x', 1)",
        ),
        (
            {"release": (1,), "pre": ("a", -1)},
            "pre must be a tuple of ('a'|'b'|'rc', non-negative int), got ('a', -1)",
        ),
        (
            {"release": (1,), "pre": ("a",)},
            "pre must be a tuple of ('a'|'b'|'rc', non-negative int), got ('a',)",
        ),
        (
            {"release": (1,), "post": -1},
            "post must be non-negative integer, got -1",
        ),
        (
            {"release": (1,), "post": "1"},
            "post must be non-negative integer, got 1",
        ),
        (
            {"release": (1,), "dev": -1},
            "dev must be non-negative integer, got -1",
        ),
        (
            {"release": (1,), "dev": 1.5},
            "dev must be non-negative integer, got 1.5",
        ),
        (
            {"release": (1,), "local": ""},
            "local must be a valid version string, got ''",
        ),
        (
            {"release": (1,), "local": "a+b"},
            "local must be a valid version string, got 'a+b'",
        ),
        (
            {"release": (1,), "local": 1},
            "local must be a valid version string, got 1",
        ),
    ],
)
def test_from_parts_rejects_invalid_parts(
    parts: dict[str, object], message: str
) -> None:
    with pytest.raises(InvalidVersion) as info:
        Version.from_parts(**parts)  # type: ignore[arg-type]
    assert str(info.value) == message


def test_from_parts_requires_release_by_keyword() -> None:
    with pytest.raises(TypeError):
        Version.from_parts()  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        Version.from_parts((1,))  # type: ignore[misc]
    with pytest.raises(TypeError):
        Version.from_parts(release=(1,), bogus=1)  # type: ignore[call-arg]


@pytest.mark.parametrize(
    ("changes", "text"),
    [
        ({}, "1!2.3a4.post5.dev6+l"),
        ({"epoch": None}, "2.3a4.post5.dev6+l"),
        ({"epoch": 0}, "2.3a4.post5.dev6+l"),
        ({"epoch": 7}, "7!2.3a4.post5.dev6+l"),
        ({"release": None}, "1!0a4.post5.dev6+l"),
        ({"release": (9,)}, "1!9a4.post5.dev6+l"),
        ({"pre": None}, "1!2.3.post5.dev6+l"),
        ({"pre": ("ALPHA", 0)}, "1!2.3a0.post5.dev6+l"),
        ({"pre": ("c", 2)}, "1!2.3rc2.post5.dev6+l"),
        ({"post": None}, "1!2.3a4.dev6+l"),
        ({"post": 0}, "1!2.3a4.post0.dev6+l"),
        ({"dev": None}, "1!2.3a4.post5+l"),
        ({"dev": 0}, "1!2.3a4.post5.dev0+l"),
        ({"local": None}, "1!2.3a4.post5.dev6"),
        ({"local": "X.01"}, "1!2.3a4.post5.dev6+x.1"),
        (
            {"pre": None, "post": None, "dev": None, "local": None},
            "1!2.3",
        ),
    ],
)
def test_replace_gives_the_changed_version(
    changes: dict[str, object], text: str
) -> None:
    original = Version("1!2.3a4.post5.dev6+l")
    hash(original)
    changed = original.__replace__(**changes)  # type: ignore[arg-type]
    assert isinstance(changed, Version)
    assert str(changed) == text
    assert changed == Version(text)
    assert hash(changed) == hash(Version(text))
    # The version that was replaced is left as it was.
    assert str(original) == "1!2.3a4.post5.dev6+l"
    assert original == Version("1!2.3a4.post5.dev6+l")


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"epoch": -1}, "epoch must be non-negative integer, got -1"),
        (
            {"release": ()},
            "release must be a non-empty tuple of non-negative integers, got ()",
        ),
        (
            {"pre": ("z", 1)},
            "pre must be a tuple of ('a'|'b'|'rc', non-negative int), got ('z', 1)",
        ),
        ({"post": -1}, "post must be non-negative integer, got -1"),
        ({"dev": "x"}, "dev must be non-negative integer, got x"),
        ({"local": "a b"}, "local must be a valid version string, got 'a b'"),
    ],
)
def test_replace_rejects_invalid_parts(changes: dict[str, object], message: str) -> None:
    v = Version("1!2.3a4.post5.dev6+l")
    with pytest.raises(InvalidVersion) as info:
        v.__replace__(**changes)  # type: ignore[arg-type]
    assert str(info.value) == message
    assert str(v) == "1!2.3a4.post5.dev6+l"


def test_replace_rejects_unknown_and_positional_arguments() -> None:
    v = Version("1.2.3")
    with pytest.raises(TypeError):
        v.__replace__(bogus=1)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        v.__replace__(1)  # type: ignore[misc]


@pytest.mark.parametrize(
    ("text", "state"),
    [
        ("1.0", (0, (1, 0), None, None, None, None)),
        ("1.0+ABC.01.x", (0, (1, 0), None, None, None, ("abc", 1, "x"))),
        (
            "1!2.3.4a5.post6.dev7+zzz.1",
            (1, (2, 3, 4), ("a", 5), ("post", 6), ("dev", 7), ("zzz", 1)),
        ),
    ],
)
def test_getstate_is_a_six_item_tuple(text: str, state: tuple[object, ...]) -> None:
    v = Version(text)
    assert v.__getstate__() == state
    # Comparing and hashing does not change the state.
    hash(v)
    assert v == Version(text)
    assert v.__getstate__() == state

    restored = Version("9.9")
    restored.__setstate__(v.__getstate__())
    assert restored == v
    assert str(restored) == str(v)
    assert restored.__getstate__() == state


@pytest.mark.parametrize(
    ("state", "text"),
    [
        (
            (1, (2, 3), ("a", 5), ("post", 6), ("dev", 7), ("zzz", 1)),
            "1!2.3a5.post6.dev7+zzz.1",
        ),
        ((0, (1, 0), None, None, None, None), "1.0"),
        ((None, {"_epoch": 0, "_release": (1, 2, 3)}), "1.2.3"),
        (
            (None, {"_epoch": 2, "_release": (1,), "_pre": ("rc", 1), "_local": ("a",)}),
            "2!1rc1+a",
        ),
    ],
)
def test_setstate_replaces_the_version_and_its_hash(state: object, text: str) -> None:
    v = Version("9.9")
    old_hash = hash(v)
    assert v == Version("9.9")

    v.__setstate__(state)

    assert str(v) == text
    assert v == Version(text)
    assert v != Version("9.9")
    assert hash(v) == hash(Version(text))
    assert old_hash == hash(Version("9.9"))


@pytest.mark.parametrize(
    "state",
    [
        {"bad_key": 123},
        (None, "not_a_dict"),
        (1, 2, 3),
        12345,
        None,
        [0, (1,), None, None, None, None],
    ],
)
def test_setstate_rejects_an_unknown_state(state: object) -> None:
    v = Version("1.0")
    with pytest.raises(TypeError) as info:
        v.__setstate__(state)
    assert str(info.value) == f"Cannot restore Version from {state!r}"


@pytest.mark.parametrize(
    "text", ["0", "1.0", "1.0.0", "2!1.0a1.post2.dev3+abc.5", "1.0+5"]
)
def test_pickle_round_trip_keeps_value_and_trailing_zeros(text: str) -> None:
    v = Version(text)
    hash(v)
    for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
        loaded = pickle.loads(pickle.dumps(v, protocol))
        assert isinstance(loaded, Version)
        assert str(loaded) == text
        assert loaded == v
        assert hash(loaded) == hash(v)
        assert loaded.release == v.release
