"""Contract tests for ``packaging.utils.parse_sdist_filename``."""

from __future__ import annotations

import pytest

from packaging.utils import (
    InvalidSdistFilename,
    canonicalize_name,
    parse_sdist_filename,
)
from packaging.version import Version


@pytest.mark.parametrize(
    ("filename", "name", "version"),
    [
        ("foo-1.0.tar.gz", "foo", "1.0"),
        ("foo-1.0.zip", "foo", "1.0"),
        ("a-0.zip", "a", "0"),
        ("Foo_Bar.baz-1.0.0.tar.gz", "foo-bar-baz", "1.0.0"),
        ("foo-bar-1.0.tar.gz", "foo-bar", "1.0"),
        ("foo-bar-baz-2.0rc1.zip", "foo-bar-baz", "2.0rc1"),
        ("foo-v1.0.tar.gz", "foo", "1.0"),
        ("foo-1.0+L.1.tar.gz", "foo", "1.0+l.1"),
        ("foo-1!2.0.zip", "foo", "1!2.0"),
        ("foo_b\u00e1r-1.0.zip", "foo-b\u00e1r", "1.0"),
    ],
)
def test_parse_sdist_filename(filename: str, name: str, version: str) -> None:
    result = parse_sdist_filename(filename)
    assert result == (name, Version(version))
    assert isinstance(result, tuple)
    parsed_name, parsed_version = result
    assert isinstance(parsed_name, str)
    assert isinstance(parsed_version, Version)
    assert str(parsed_version) == version


def test_version_keeps_its_trailing_zeros() -> None:
    _, version = parse_sdist_filename("pkg-1.0.0.tar.gz")
    assert str(version) == "1.0.0"
    assert version.release == (1, 0, 0)


def test_name_and_version_are_split_on_the_last_dash() -> None:
    # A PEP 440 version holds no dash, so everything before the last one is
    # the project name.
    assert parse_sdist_filename("foo-1.0-1.tar.gz") == ("foo-1-0", Version("1"))
    assert parse_sdist_filename("a-b-c-d-3.zip") == ("a-b-c-d", Version("3"))


def test_name_is_canonicalized_but_not_validated() -> None:
    assert parse_sdist_filename("--1.0.zip") == ("-", Version("1.0"))
    assert parse_sdist_filename("foo--1.0.zip") == ("foo-", Version("1.0"))
    name, _ = parse_sdist_filename("Some__Odd..Name-2.tar.gz")
    assert name == canonicalize_name("Some__Odd..Name")
    assert name == "some-odd-name"


@pytest.mark.parametrize(
    "filename",
    [
        "",
        "foo-1.0",
        "foo-1.0.xz",
        "foo-1.0.tar",
        "foo-1.0.gz",
        "foo-1.0.tar.bz2",
        "foo-1.0.TAR.GZ",
        "foo-1.0.ZIP",
        "foo-1.0.tar.gz ",
        "foo-1.0.whl",
    ],
)
def test_wrong_extension_is_rejected(filename: str) -> None:
    with pytest.raises(InvalidSdistFilename) as excinfo:
        parse_sdist_filename(filename)
    assert str(excinfo.value) == (
        "Invalid sdist filename (extension must be '.tar.gz' or '.zip'):"
        f" {filename!r}"
    )


@pytest.mark.parametrize(
    "filename",
    ["foo1.0.tar.gz", "foo.zip", ".tar.gz", ".zip", "foo_1.0.zip"],
)
def test_missing_separator_is_rejected(filename: str) -> None:
    with pytest.raises(InvalidSdistFilename) as excinfo:
        parse_sdist_filename(filename)
    assert str(excinfo.value) == f"Invalid sdist filename: {filename!r}"


@pytest.mark.parametrize("filename", ["-1.0.tar.gz", "-1.0.zip", "-.zip", "-x.tar.gz"])
def test_empty_project_name_is_rejected(filename: str) -> None:
    with pytest.raises(InvalidSdistFilename) as excinfo:
        parse_sdist_filename(filename)
    assert str(excinfo.value) == (
        f"Invalid sdist filename (empty project name): {filename!r}"
    )


@pytest.mark.parametrize(
    "filename",
    [
        "foo-1.x.tar.gz",
        "foo-.zip",
        "foo-bar.zip",
        "foo-1.0.zip.tar.gz",
        "foo-1.0.tar.gz.zip",
        "foo-1.0.tar.tar.gz",
    ],
)
def test_invalid_version_is_rejected(filename: str) -> None:
    with pytest.raises(InvalidSdistFilename) as excinfo:
        parse_sdist_filename(filename)
    assert str(excinfo.value) == (
        f"Invalid sdist filename (invalid version): {filename!r}"
    )


def test_invalid_sdist_filename_is_caught_as_value_error() -> None:
    with pytest.raises(ValueError, match="Invalid sdist filename") as excinfo:
        parse_sdist_filename("foo-1.0.xz")
    assert isinstance(excinfo.value, InvalidSdistFilename)


def test_parsing_again_after_a_failure_gives_the_same_result() -> None:
    first = parse_sdist_filename("foo-1.0.tar.gz")
    with pytest.raises(InvalidSdistFilename):
        parse_sdist_filename("foo-1.0.tar")
    second = parse_sdist_filename("foo-1.0.tar.gz")
    assert first == second == ("foo", Version("1.0"))
    # The archive kind does not change what is parsed.
    assert parse_sdist_filename("foo-1.0.zip") == first
