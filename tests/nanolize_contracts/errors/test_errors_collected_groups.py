# ruff: noqa: INP001
from __future__ import annotations

from typing import Any

import pytest

from packaging.dependency_groups import (
    DependencyGroupResolver,
    DuplicateGroupNames,
    InvalidDependencyGroupObject,
    resolve_dependency_groups,
)
from packaging.errors import ExceptionGroup
from packaging.metadata import InvalidMetadata, Metadata
from packaging.requirements import InvalidRequirement

EXPECTED_END = "Expected semicolon (after name with no version specifier) or end"
BAD_X = f"{EXPECTED_END}\n    x !!\n      ^"
BAD_Y = f"{EXPECTED_END}\n    y !!\n      ^"
MALFORMED_A = "[dependency-groups] data for 'a' was malformed"
MALFORMED_B = "[dependency-groups] data for 'b' was malformed"
MALFORMED_BAD = "[dependency-groups] data for 'bad' was malformed"
MALFORMED_BIG = "[dependency-groups] data for 'big' was malformed"
MALFORMED_ABSENT = "[dependency-groups] data for 'absent' was malformed"


def test_no_group_when_nothing_was_collected_for_metadata() -> None:
    meta = Metadata.from_raw(
        {"metadata_version": "2.1", "name": "foo", "version": "1.0"}
    )

    assert meta.name == "foo"


def test_no_group_when_nothing_was_collected_for_email_metadata() -> None:
    meta = Metadata.from_email("Metadata-Version: 2.6\nName: packaging\nVersion: 1.0\n")

    assert meta.name == "packaging"
    assert str(meta.version) == "1.0"


def test_no_group_when_nothing_was_collected_for_dependency_groups() -> None:
    groups: Any = {"test": ["pytest"], "docs": [{"include-group": "test"}, "furo"]}

    assert resolve_dependency_groups(groups, "docs") == ("pytest", "furo")


def test_single_metadata_error_is_raised_as_a_group_of_one() -> None:
    with pytest.raises(ExceptionGroup) as exc_info:
        Metadata.from_raw(
            {"metadata_version": "2.1", "name": "foo", "version": "bad version"}
        )

    group = exc_info.value
    assert group.message == "invalid metadata"
    assert len(group.exceptions) == 1
    assert isinstance(group.exceptions[0], InvalidMetadata)
    assert str(group.exceptions[0]) == "'bad version' is invalid for 'version'"


def test_every_metadata_error_is_gathered_into_one_group() -> None:
    with pytest.raises(ExceptionGroup) as exc_info:
        Metadata.from_raw({})

    group = exc_info.value
    assert group.message == "invalid metadata"
    assert len(group.exceptions) == 3
    assert all(isinstance(exc, InvalidMetadata) for exc in group.exceptions)
    assert sorted(str(exc) for exc in group.exceptions) == [
        "'name' is a required field",
        "'version' is a required field",
        "None is not a valid metadata version",
    ]


def test_email_metadata_errors_are_gathered_under_the_email_message() -> None:
    with pytest.raises(ExceptionGroup) as exc_info:
        Metadata.from_email("")

    group = exc_info.value
    assert group.message == "invalid or unparsed metadata"
    assert len(group.exceptions) == 3
    assert all(isinstance(exc, InvalidMetadata) for exc in group.exceptions)
    assert sorted(str(exc) for exc in group.exceptions) == [
        "'name' is a required field",
        "'version' is a required field",
        "None is not a valid metadata version",
    ]


def test_email_metadata_with_one_unparsed_field_gives_a_group_of_one() -> None:
    with pytest.raises(ExceptionGroup) as exc_info:
        Metadata.from_email(
            "Metadata-Version: 2.6\n"
            "Name: packaging\n"
            "Version: 1.0\n"
            "Unknown-Field: value\n"
        )

    group = exc_info.value
    assert group.message == "invalid or unparsed metadata"
    assert len(group.exceptions) == 1
    assert isinstance(group.exceptions[0], InvalidMetadata)
    assert str(group.exceptions[0]) == "unrecognized field: 'unknown-field'"


def test_resolver_construction_gathers_every_duplicate_name_in_order() -> None:
    groups: Any = {"test": ["pytest"], "Test": ["x"], "a.b": [], "a_b": []}

    with pytest.raises(ExceptionGroup) as exc_info:
        DependencyGroupResolver(groups)

    group = exc_info.value
    assert group.message == "[dependency-groups] data was invalid"
    assert len(group.exceptions) == 2
    assert all(isinstance(exc, DuplicateGroupNames) for exc in group.exceptions)
    assert [str(exc) for exc in group.exceptions] == [
        "Duplicate dependency group names: test (test, Test)",
        "Duplicate dependency group names: a-b (a.b, a_b)",
    ]


def test_errors_of_included_groups_are_gathered_in_the_order_found() -> None:
    groups: Any = {
        "a": [{"include-group": "b"}, "x !!"],
        "b": ["y !!", {"foo": "bar"}],
    }

    with pytest.raises(ExceptionGroup) as exc_info:
        resolve_dependency_groups(groups, "a")

    group = exc_info.value
    assert group.message == MALFORMED_A
    assert len(group.exceptions) == 3
    assert isinstance(group.exceptions[0], InvalidRequirement)
    assert str(group.exceptions[0]) == BAD_X
    assert isinstance(group.exceptions[1], InvalidRequirement)
    assert str(group.exceptions[1]) == BAD_Y
    assert isinstance(group.exceptions[2], InvalidDependencyGroupObject)
    assert str(group.exceptions[2]) == "Invalid dependency group item: {'foo': 'bar'}"


def test_many_errors_are_all_kept_in_one_group() -> None:
    groups: Any = {"big": list(range(25))}

    with pytest.raises(ExceptionGroup) as exc_info:
        resolve_dependency_groups(groups, "big")

    group = exc_info.value
    assert group.message == MALFORMED_BIG
    assert len(group.exceptions) == 25
    assert all(isinstance(exc, TypeError) for exc in group.exceptions)
    assert [str(exc) for exc in group.exceptions] == [
        f"Invalid dependency group item: {number}" for number in range(25)
    ]


def test_group_names_the_failing_group_after_an_earlier_one_succeeded() -> None:
    groups: Any = {"a": ["x"], "b": ["y !!"]}

    with pytest.raises(ExceptionGroup) as exc_info:
        resolve_dependency_groups(groups, "a", "b")

    group = exc_info.value
    assert group.message == MALFORMED_B
    assert len(group.exceptions) == 1
    assert isinstance(group.exceptions[0], InvalidRequirement)
    assert str(group.exceptions[0]) == BAD_Y


def test_repeated_failures_do_not_accumulate_errors_between_calls() -> None:
    groups: Any = {"good": ["pytest"], "bad": ["y !!"]}
    resolver = DependencyGroupResolver(groups)

    for _ in range(2):
        with pytest.raises(ExceptionGroup) as exc_info:
            resolver.resolve("bad")
        assert exc_info.value.message == MALFORMED_BAD
        assert [str(exc) for exc in exc_info.value.exceptions] == [BAD_Y]

    assert [str(requirement) for requirement in resolver.resolve("good")] == ["pytest"]

    with pytest.raises(ExceptionGroup) as exc_info:
        resolver.lookup("bad")
    assert exc_info.value.message == MALFORMED_BAD
    assert [str(exc) for exc in exc_info.value.exceptions] == [BAD_Y]

    with pytest.raises(ExceptionGroup) as exc_info:
        resolver.lookup("absent")
    assert exc_info.value.message == MALFORMED_ABSENT
    assert len(exc_info.value.exceptions) == 1
    assert isinstance(exc_info.value.exceptions[0], LookupError)
    assert str(exc_info.value.exceptions[0]) == "Dependency group 'absent' not found"
