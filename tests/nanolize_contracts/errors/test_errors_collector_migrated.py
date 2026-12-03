# ruff: noqa: INP001
from __future__ import annotations

from typing import Any

import pytest

import packaging.errors
from packaging.dependency_groups import DependencyGroupResolver
from packaging.metadata import InvalidMetadata, Metadata
from packaging.requirements import InvalidRequirement

EXPECTED_END = "Expected semicolon (after name with no version specifier) or end"
FIRST_BAD = f"{EXPECTED_END}\n    first bad !!\n          ^"
SECOND_BAD = f"{EXPECTED_END}\n    second bad !!\n           ^"
MALFORMED_TEST = "[dependency-groups] data for 'test' was malformed"
MALFORMED_MISSING = "[dependency-groups] data for 'missing' was malformed"
MISSING_NOT_FOUND = "Dependency group 'missing' not found"
BAD_METADATA_VERSION = "'0.0' is not a valid metadata version"


def test_error_collector_collect() -> None:
    # Two errors raised while single items are parsed and a third one that is
    # reported directly end up, in that order, in one group.
    groups: Any = {"test": ["first bad !!", "second bad !!", 5]}
    resolver = DependencyGroupResolver(groups)

    with pytest.raises(packaging.errors.ExceptionGroup) as exc_info:
        resolver.lookup("test")

    exception_group = exc_info.value
    assert exception_group.message == MALFORMED_TEST
    assert len(exception_group.exceptions) == 3
    assert isinstance(exception_group.exceptions[0], InvalidRequirement)
    assert str(exception_group.exceptions[0]) == FIRST_BAD
    assert isinstance(exception_group.exceptions[1], InvalidRequirement)
    assert str(exception_group.exceptions[1]) == SECOND_BAD
    assert isinstance(exception_group.exceptions[2], TypeError)
    assert str(exception_group.exceptions[2]) == "Invalid dependency group item: 5"


def test_error_collector_on_exit() -> None:
    # One error reported inside a block that raises its group when it is left.
    groups: Any = {"test": ["pytest"]}
    resolver = DependencyGroupResolver(groups)

    with pytest.raises(packaging.errors.ExceptionGroup) as exc_info:
        resolver.lookup("missing")

    exception_group = exc_info.value
    assert exception_group.message == MALFORMED_MISSING
    assert len(exception_group.exceptions) == 1
    assert isinstance(exception_group.exceptions[0], LookupError)
    assert str(exception_group.exceptions[0]) == MISSING_NOT_FOUND


def test_error_collector_collect_specific_exception() -> None:
    # An error of the one class that is collected is kept and raised in the group.
    with pytest.raises(packaging.errors.ExceptionGroup) as exc_info:
        Metadata.from_raw({"metadata_version": "0.0", "name": "foo", "version": "1.0"})

    exception_group = exc_info.value
    assert exception_group.message == "invalid metadata"
    assert len(exception_group.exceptions) == 1
    assert isinstance(exception_group.exceptions[0], InvalidMetadata)
    assert str(exception_group.exceptions[0]) == BAD_METADATA_VERSION
