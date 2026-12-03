"""Contract tests for the public types and exceptions of ``packaging.utils``."""

from __future__ import annotations

import typing

import pytest

from packaging.utils import (
    BuildTag,
    InvalidName,
    InvalidSdistFilename,
    InvalidWheelFilename,
    NormalizedName,
    canonicalize_name,
    parse_sdist_filename,
    parse_wheel_filename,
)


@pytest.mark.parametrize(
    "error", [InvalidName, InvalidSdistFilename, InvalidWheelFilename]
)
def test_exceptions_are_value_errors_carrying_their_message(
    error: type[ValueError],
) -> None:
    assert issubclass(error, ValueError)
    instance = error("some message")
    assert isinstance(instance, ValueError)
    assert str(instance) == "some message"
    assert instance.args == ("some message",)
    with pytest.raises(error, match="some message"):
        raise instance


def test_exception_classes_are_unrelated_to_each_other() -> None:
    errors = [InvalidName, InvalidSdistFilename, InvalidWheelFilename]
    for first in errors:
        for second in errors:
            assert issubclass(first, second) == (first == second)


def test_each_function_raises_its_own_exception() -> None:
    with pytest.raises(InvalidName) as name_error:
        canonicalize_name("-", validate=True)
    assert not isinstance(name_error.value, InvalidSdistFilename)
    assert not isinstance(name_error.value, InvalidWheelFilename)

    with pytest.raises(InvalidWheelFilename) as wheel_error:
        parse_wheel_filename("foo-1.0.tar.gz")
    assert not isinstance(wheel_error.value, (InvalidName, InvalidSdistFilename))

    with pytest.raises(InvalidSdistFilename) as sdist_error:
        parse_sdist_filename("foo-1.0-py3-none-any.whl")
    assert not isinstance(sdist_error.value, (InvalidName, InvalidWheelFilename))


def test_filename_parsers_do_not_validate_the_name_as_canonicalize_does() -> None:
    # A name that canonicalize_name(validate=True) refuses is still parsed
    # out of a file name, in its canonical form.
    with pytest.raises(InvalidName):
        canonicalize_name("_foo", validate=True)
    assert parse_wheel_filename("_foo-1-py3-none-any.whl")[0] == "-foo"
    assert parse_sdist_filename("_foo-1.zip")[0] == "-foo"


def test_normalized_name_is_a_string_marker() -> None:
    name = NormalizedName("foo-bar")
    assert name == "foo-bar"
    assert isinstance(name, str)
    assert name.upper() == "FOO-BAR"
    assert canonicalize_name("Foo_Bar") == name
    assert parse_sdist_filename("Foo_Bar-1.zip")[0] == name
    assert parse_wheel_filename("Foo_Bar-1-py3-none-any.whl")[0] == name


def test_build_tag_is_empty_tuple_or_number_and_suffix() -> None:
    members = typing.get_args(BuildTag)
    assert len(members) == 2
    assert all(typing.get_origin(member) == tuple for member in members)
    assert sorted((typing.get_args(member) for member in members), key=len) == [
        (),
        (int, str),
    ]
    # The two shapes are the ones a parsed wheel file name gives.
    assert parse_wheel_filename("foo-1-py3-none-any.whl")[2] == ()
    assert parse_wheel_filename("foo-1-12b-py3-none-any.whl")[2] == (12, "b")
