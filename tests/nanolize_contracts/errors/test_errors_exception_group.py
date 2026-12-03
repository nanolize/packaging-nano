# ruff: noqa: INP001
from __future__ import annotations

import pytest

import packaging.errors
import packaging.metadata
from packaging.metadata import InvalidMetadata, Metadata


def test_errors_group_keeps_message_and_exceptions_in_order() -> None:
    first = ValueError("one")
    second = KeyError("two")
    third = TypeError("three")

    group = packaging.errors.ExceptionGroup("several problems", [first, second, third])

    assert isinstance(group, Exception)
    assert group.message == "several problems"
    assert list(group.exceptions) == [first, second, third]


def test_errors_group_with_a_single_exception() -> None:
    only = RuntimeError("not important")

    group = packaging.errors.ExceptionGroup("message", [only])

    assert group.message == "message"
    assert list(group.exceptions) == [only]


def test_errors_group_repr_shows_class_message_and_exceptions() -> None:
    group = packaging.errors.ExceptionGroup(
        "message", [RuntimeError("not important"), ValueError("bad value")]
    )

    assert repr(group) == (
        "ExceptionGroup('message', "
        "[RuntimeError('not important'), ValueError('bad value')])"
    )


def test_errors_group_repr_quotes_the_message_like_a_string_repr() -> None:
    group = packaging.errors.ExceptionGroup("it's broken", [KeyError("name")])

    assert repr(group) == "ExceptionGroup(\"it's broken\", [KeyError('name')])"


def test_metadata_group_keeps_message_and_exceptions_in_order() -> None:
    first = ValueError("one")
    second = KeyError("two")

    group = packaging.metadata.ExceptionGroup("several problems", [first, second])

    assert isinstance(group, Exception)
    assert group.message == "several problems"
    assert list(group.exceptions) == [first, second]


def test_metadata_group_repr_shows_class_message_and_exceptions() -> None:
    group = packaging.metadata.ExceptionGroup(
        "message", [RuntimeError("not important")]
    )

    assert repr(group) == "ExceptionGroup('message', [RuntimeError('not important')])"


def test_group_raised_under_the_metadata_name_is_caught_under_the_errors_name() -> None:
    inner = ValueError("inner")

    with pytest.raises(packaging.errors.ExceptionGroup) as exc_info:
        raise packaging.metadata.ExceptionGroup("raised", [inner])

    assert exc_info.value.message == "raised"
    assert list(exc_info.value.exceptions) == [inner]


def test_group_raised_under_the_errors_name_is_caught_under_the_metadata_name() -> None:
    inner = ValueError("inner")

    with pytest.raises(packaging.metadata.ExceptionGroup) as exc_info:
        raise packaging.errors.ExceptionGroup("raised", [inner])

    assert exc_info.value.message == "raised"
    assert list(exc_info.value.exceptions) == [inner]


def test_validation_failure_is_a_group_under_both_public_names() -> None:
    with pytest.raises(packaging.errors.ExceptionGroup) as exc_info:
        Metadata.from_raw({"metadata_version": "0.0", "name": "foo", "version": "1.0"})

    group = exc_info.value
    assert isinstance(group, packaging.metadata.ExceptionGroup)
    assert isinstance(group, Exception)
    assert group.message == "invalid metadata"
    assert len(group.exceptions) == 1
    assert isinstance(group.exceptions[0], InvalidMetadata)
    assert str(group.exceptions[0]) == "'0.0' is not a valid metadata version"


def test_validation_failure_group_repr() -> None:
    with pytest.raises(packaging.metadata.ExceptionGroup) as exc_info:
        Metadata.from_raw({"metadata_version": "0.0", "name": "foo", "version": "1.0"})

    assert repr(exc_info.value) == (
        "ExceptionGroup('invalid metadata', "
        "[InvalidMetadata(\"'0.0' is not a valid metadata version\")])"
    )


def test_validation_without_errors_raises_no_group() -> None:
    meta = Metadata.from_raw(
        {"metadata_version": "2.1", "name": "foo", "version": "1.0"}
    )

    assert meta.name == "foo"
    assert str(meta.version) == "1.0"
