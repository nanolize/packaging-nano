"""Contract tests for name canonicalization in ``packaging.utils``."""

from __future__ import annotations

from typing import Any

import pytest

from packaging.utils import (
    InvalidName,
    NormalizedName,
    canonicalize_name,
    is_normalized_name,
)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("requests", "requests"),
        ("Django", "django"),
        ("oslo.concurrency", "oslo-concurrency"),
        ("zope_interface", "zope-interface"),
        ("foo-bar", "foo-bar"),
        ("A", "a"),
        ("7", "7"),
        ("Py.Test_Cov-2", "py-test-cov-2"),
        ("a.-_b", "a-b"),
        ("A__B..C--D", "a-b-c-d"),
        ("x" + "-" * 9 + "y", "x-y"),
        ("x" + "._" * 5 + "y", "x-y"),
    ],
)
def test_canonicalize_name_lowercases_and_collapses_separators(
    name: str, expected: str
) -> None:
    result = canonicalize_name(name)
    assert result == expected
    assert isinstance(result, str)


def test_canonicalize_name_of_empty_string_is_empty() -> None:
    assert canonicalize_name("") == ""


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("_not_legal", "-not-legal"),
        ("-a-", "-a-"),
        ("foo.", "foo-"),
        ("a1_", "a1-"),
        ("-", "-"),
        ("--", "-"),
        ("._-", "-"),
        ("a b", "a b"),
        ("Hi\n", "hi\n"),
        ("\rHI", "\rhi"),
        ("foo/bar", "foo/bar"),
        ("\u00c4B", "\u00e4b"),
    ],
)
def test_canonicalize_name_without_validation_passes_invalid_names_through(
    name: str, expected: str
) -> None:
    # Only case folding and separator collapsing happen; nothing is rejected
    # and a leading or trailing separator is kept as one hyphen.
    assert canonicalize_name(name) == expected
    assert canonicalize_name(name, validate=False) == expected


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("a", "a"),
        ("Z", "z"),
        ("0", "0"),
        ("ab", "ab"),
        ("a.b", "a-b"),
        ("a_-.b", "a-b"),
        ("Foo.Bar_baz-1", "foo-bar-baz-1"),
        ("1a", "1a"),
    ],
)
def test_canonicalize_name_validate_accepts_valid_names(
    name: str, expected: str
) -> None:
    assert canonicalize_name(name, validate=True) == expected
    assert canonicalize_name(name) == expected


@pytest.mark.parametrize(
    "name",
    [
        "",
        "-",
        ".",
        "_",
        "_a",
        "a_",
        "-a",
        "a-",
        ".a",
        "a.",
        "a b",
        " a",
        "a\n",
        "\na",
        "a\nb",
        "a/b",
        "a+b",
        "\u00e9",
        "a\u00e9b",
        "\u00c4B",
    ],
)
def test_canonicalize_name_validate_rejects_invalid_names(name: str) -> None:
    with pytest.raises(InvalidName) as excinfo:
        canonicalize_name(name, validate=True)
    assert str(excinfo.value) == f"name is invalid: {name!r}"


def test_invalid_name_is_caught_as_value_error() -> None:
    with pytest.raises(ValueError, match="name is invalid: '_x'") as excinfo:
        canonicalize_name("_x", validate=True)
    assert isinstance(excinfo.value, InvalidName)


def test_canonicalize_name_validate_is_keyword_only() -> None:
    func: Any = canonicalize_name
    with pytest.raises(TypeError):
        func("foo", True)
    assert func("Foo", validate=True) == "foo"


@pytest.mark.parametrize(
    "name",
    ["Django", "oslo.concurrency", "A__B..C--D", "_not_legal", "x--y__z", ""],
)
def test_canonicalize_name_is_idempotent(name: str) -> None:
    once = canonicalize_name(name)
    twice = canonicalize_name(once)
    assert twice == once
    # The same input gives the same answer again.
    assert canonicalize_name(name) == once


def test_canonicalize_name_after_a_rejected_call_still_works() -> None:
    with pytest.raises(InvalidName):
        canonicalize_name("bad_", validate=True)
    assert canonicalize_name("bad_") == "bad-"
    assert canonicalize_name("Good_Name", validate=True) == "good-name"
    with pytest.raises(InvalidName):
        canonicalize_name("bad_", validate=True)


def test_normalized_name_wraps_a_string_unchanged() -> None:
    wrapped = NormalizedName("some-name")
    assert wrapped == "some-name"
    assert isinstance(wrapped, str)
    # It is only a typing marker: it does not normalize what it is given.
    assert NormalizedName("Some_Name") == "Some_Name"
    assert canonicalize_name(NormalizedName("Some_Name")) == "some-name"
    assert canonicalize_name(wrapped) == wrapped


@pytest.mark.parametrize(
    "name",
    ["a", "0", "z9", "requests", "a-b", "a-b-c", "a-0", "0-a", "foo-bar2", "x" * 50],
)
def test_is_normalized_name_true(name: str) -> None:
    assert is_normalized_name(name) is True
    assert canonicalize_name(name, validate=True) == name


@pytest.mark.parametrize(
    "name",
    [
        "",
        "-",
        "Django",
        "A",
        "a-B",
        "a--b",
        "a_b",
        "a.b",
        "-a",
        "a-",
        "-not-legal",
        "a b",
        "a\n",
        "a-b\n",
        "\na",
        "\u00e9",
        "a-\u00e9",
        "a/b",
    ],
)
def test_is_normalized_name_false(name: str) -> None:
    assert is_normalized_name(name) is False


@pytest.mark.parametrize(
    "name",
    ["Django", "oslo.concurrency", "Foo___Bar", "a.-_b", "X", "1--1"],
)
def test_canonical_form_of_a_valid_name_is_normalized(name: str) -> None:
    assert is_normalized_name(name) is False
    assert is_normalized_name(canonicalize_name(name, validate=True)) is True


def test_roundtripping_name_with_edge_hyphen_is_not_normalized() -> None:
    # canonicalize_name leaves the leading hyphen, so the value roundtrips,
    # yet it is not a normalized name.
    assert canonicalize_name("_not_legal") == "-not-legal"
    assert canonicalize_name("-not-legal") == "-not-legal"
    assert is_normalized_name("-not-legal") is False
    assert is_normalized_name("not-legal") is True
