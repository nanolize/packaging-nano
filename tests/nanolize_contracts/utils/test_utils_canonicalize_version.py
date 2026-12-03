"""Contract tests for ``packaging.utils.canonicalize_version``."""

from __future__ import annotations

from typing import Any

import pytest

from packaging.utils import canonicalize_version
from packaging.version import Version


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        ("1.0.1", "1.0.1"),
        ("1.0.0", "1"),
        ("1.4.0.0.0", "1.4"),
        ("1.0.0.0", "1"),
        ("1.10", "1.10"),
        ("10.0", "10"),
        ("100", "100"),
        ("0.1.0", "0.1"),
        ("1.0.0.1", "1.0.0.1"),
        ("2.0.3.0", "2.0.3"),
    ],
)
def test_strips_trailing_zeros_of_release_by_default(
    version: str, expected: str
) -> None:
    assert canonicalize_version(version) == expected
    assert canonicalize_version(version, strip_trailing_zero=True) == expected


@pytest.mark.parametrize(
    ("version", "expected"),
    [("0", "0"), ("0.0", "0"), ("0.0.0", "0"), ("1!0.0", "1!0"), ("0.0rc1", "0rc1")],
)
def test_all_zero_release_keeps_one_zero(version: str, expected: str) -> None:
    assert canonicalize_version(version) == expected


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        ("1.0.0rc1", "1rc1"),
        ("1.0a0", "1a0"),
        ("1.0.post1", "1.post1"),
        ("1.0.0.dev1", "1.dev1"),
        ("1.0.0a0.post0.dev0", "1a0.post0.dev0"),
        ("1.0.0+local.0", "1+local.0"),
        ("1.0+0", "1+0"),
        ("3!1.0", "3!1"),
        ("2!1.0.0.post0.dev0+ubuntu.1.0", "2!1.post0.dev0+ubuntu.1.0"),
    ],
)
def test_only_the_release_segment_is_trimmed(version: str, expected: str) -> None:
    assert canonicalize_version(version) == expected


@pytest.mark.parametrize(
    ("version", "stripped", "kept"),
    [
        ("v1.0", "1", "1.0"),
        (" 1.0 ", "1", "1.0"),
        ("01.00", "1", "1.0"),
        ("0!1.0", "1", "1.0"),
        ("1.0alpha1", "1a1", "1.0a1"),
        ("1.0c1", "1rc1", "1.0rc1"),
        ("1.0.DEV", "1.dev0", "1.0.dev0"),
        ("1.0-1", "1.post1", "1.0.post1"),
        ("1.0-r4", "1.post4", "1.0.post4"),
        ("1.0.0+LOCAL_1-x", "1+local.1.x", "1.0.0+local.1.x"),
    ],
)
def test_valid_version_strings_are_normalized(
    version: str, stripped: str, kept: str
) -> None:
    assert canonicalize_version(version) == stripped
    assert canonicalize_version(version, strip_trailing_zero=False) == kept


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        ("1.4.0", "1.4.0"),
        ("1.0", "1.0"),
        ("0.0.0", "0.0.0"),
        ("1.0.0.0", "1.0.0.0"),
        ("1!0.0", "1!0.0"),
        ("1.0.0rc1", "1.0.0rc1"),
        ("1.0.0+local.0", "1.0.0+local.0"),
    ],
)
def test_strip_trailing_zero_false_keeps_the_release(
    version: str, expected: str
) -> None:
    assert canonicalize_version(version, strip_trailing_zero=False) == expected
    assert canonicalize_version(version, strip_trailing_zero=False) == str(
        Version(version)
    )


@pytest.mark.parametrize(
    "version",
    [
        "",
        "lolwat",
        "foo bar baz",
        "1.0.1-test7",
        "1..0",
        "1.0 foo",
        "1.0.0.x",
        "1.0.0-",
    ],
)
def test_invalid_version_strings_are_returned_unaltered(version: str) -> None:
    assert canonicalize_version(version) == version
    assert canonicalize_version(version, strip_trailing_zero=False) == version


@pytest.mark.parametrize(
    ("version", "stripped", "kept"),
    [
        ("1.4.0", "1.4", "1.4.0"),
        ("1.0.0", "1", "1.0.0"),
        ("0.0", "0", "0.0"),
        ("1.0a1", "1a1", "1.0a1"),
        ("1!2.0.0+L.0", "1!2+l.0", "1!2.0.0+l.0"),
        ("7", "7", "7"),
    ],
)
def test_accepts_version_objects(version: str, stripped: str, kept: str) -> None:
    result = canonicalize_version(Version(version))
    assert result == stripped
    assert isinstance(result, str)
    assert canonicalize_version(Version(version), strip_trailing_zero=False) == kept


def test_version_object_is_left_unchanged_across_calls() -> None:
    version = Version("2.0.0.post1")
    assert canonicalize_version(version) == "2.post1"
    # The argument still carries its full release afterwards.
    assert str(version) == "2.0.0.post1"
    assert version.release == (2, 0, 0)
    assert version == Version("2.0.0.post1")
    assert canonicalize_version(version, strip_trailing_zero=False) == "2.0.0.post1"
    assert canonicalize_version(version) == "2.post1"


def test_canonical_form_is_stable_when_canonicalized_again() -> None:
    for version in ["1.0.0", "1.4.0.0", "0.0", "1.0rc0", "100!0.0", "lolwat"]:
        once = canonicalize_version(version)
        assert canonicalize_version(once) == once


def test_versions_differing_only_by_trailing_zeros_share_a_canonical_form() -> None:
    forms = {canonicalize_version(v) for v in ["1.2", "1.2.0", "1.2.0.0", "1.2.00"]}
    assert forms == {"1.2"}
    kept = {
        canonicalize_version(v, strip_trailing_zero=False)
        for v in ["1.2", "1.2.0", "1.2.0.0"]
    }
    assert kept == {"1.2", "1.2.0", "1.2.0.0"}


def test_strip_trailing_zero_is_keyword_only() -> None:
    func: Any = canonicalize_version
    with pytest.raises(TypeError):
        func("1.0", False)
    assert func("1.0", strip_trailing_zero=False) == "1.0"
