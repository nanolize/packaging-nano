# ruff: noqa: INP001
from __future__ import annotations

from typing import Any

import packaging.errors
import packaging.metadata
from packaging.dependency_groups import (
    DependencyGroupResolver,
    resolve_dependency_groups,
)
from packaging.metadata import Metadata


def describe(group: packaging.errors.ExceptionGroup) -> list[Any]:
    return [group.message, [repr(exc) for exc in group.exceptions]]


def resolve_or_describe(resolver: DependencyGroupResolver, name: str) -> list[Any]:
    try:
        return [str(requirement) for requirement in resolver.resolve(name)]
    except packaging.errors.ExceptionGroup as group:
        return describe(group)


def scenario_errors_group_repr_two_exceptions() -> str:
    group = packaging.errors.ExceptionGroup("message", [ValueError("a"), KeyError("b")])
    return repr(group)


def scenario_metadata_group_repr_message_with_quotes() -> str:
    group = packaging.metadata.ExceptionGroup("it's \"bad\"", [RuntimeError("x")])
    return repr(group)


def scenario_errors_group_nested_group_attributes() -> list[Any]:
    inner = packaging.errors.ExceptionGroup("inner", [ValueError("deep")])
    outer = packaging.errors.ExceptionGroup("outer", [inner, TypeError("flat")])
    return [describe(outer), describe(inner)]


def scenario_from_raw_bad_metadata_version_only() -> list[Any]:
    try:
        Metadata.from_raw({"metadata_version": "0.0", "name": "foo", "version": "1.0"})
    except packaging.errors.ExceptionGroup as group:
        return describe(group)
    return []


def scenario_from_raw_bad_metadata_version_group_repr() -> str:
    try:
        Metadata.from_raw({"metadata_version": "9.9", "name": "foo", "version": "1.0"})
    except packaging.errors.ExceptionGroup as group:
        return repr(group)
    return ""


def scenario_from_raw_empty_mapping_sorted() -> list[Any]:
    try:
        Metadata.from_raw({})
    except packaging.errors.ExceptionGroup as group:
        return [group.message, sorted(repr(exc) for exc in group.exceptions)]
    return []


def scenario_from_raw_field_newer_than_metadata_version() -> list[Any]:
    try:
        Metadata.from_raw(
            {
                "metadata_version": "2.1",
                "name": "foo",
                "version": "1.0",
                "license_files": ["LICENSE"],
            }
        )
    except packaging.errors.ExceptionGroup as group:
        return describe(group)
    return []


def scenario_from_raw_valid_minimal_metadata() -> list[str]:
    meta = Metadata.from_raw(
        {"metadata_version": "2.1", "name": "foo", "version": "1.0"}
    )
    return [meta.metadata_version, meta.name, str(meta.version)]


def scenario_from_email_empty_text_sorted() -> list[Any]:
    try:
        Metadata.from_email("")
    except packaging.errors.ExceptionGroup as group:
        return [group.message, sorted(repr(exc) for exc in group.exceptions)]
    return []


def scenario_from_email_two_unknown_fields_sorted() -> list[Any]:
    try:
        Metadata.from_email(
            "Metadata-Version: 2.6\n"
            "Name: packaging\n"
            "Version: 1.0\n"
            "Unknown-Field: value\n"
            "Other: 1\n"
        )
    except packaging.errors.ExceptionGroup as group:
        return [group.message, sorted(repr(exc) for exc in group.exceptions)]
    return []


def scenario_resolver_two_duplicate_names() -> list[Any]:
    groups: Any = {"test": ["pytest"], "Test": ["x"], "a.b": [], "a_b": []}
    try:
        DependencyGroupResolver(groups)
    except packaging.errors.ExceptionGroup as group:
        return describe(group)
    return []


def scenario_lookup_two_bad_requirements_then_bad_item() -> list[Any]:
    groups: Any = {"test": ["first bad !!", "second bad !!", 5]}
    try:
        DependencyGroupResolver(groups).lookup("test")
    except packaging.errors.ExceptionGroup as group:
        return describe(group)
    return []


def scenario_lookup_missing_group() -> list[Any]:
    groups: Any = {"test": ["pytest"]}
    try:
        DependencyGroupResolver(groups).lookup("missing")
    except packaging.errors.ExceptionGroup as group:
        return describe(group)
    return []


def scenario_resolve_include_with_errors_in_both_groups() -> list[Any]:
    groups: Any = {
        "a": [{"include-group": "b"}, "x !!"],
        "b": ["y !!", {"foo": "bar"}],
    }
    try:
        resolve_dependency_groups(groups, "a")
    except packaging.errors.ExceptionGroup as group:
        return describe(group)
    return []


def scenario_resolve_bad_group_twice_then_good_group() -> list[Any]:
    groups: Any = {"good": ["pytest"], "bad": ["y !!", 7]}
    resolver = DependencyGroupResolver(groups)
    names = ("bad", "bad", "good", "bad")
    return [resolve_or_describe(resolver, name) for name in names]


def scenario_resolve_string_instead_of_list_uncaught() -> None:
    groups: Any = {"test": "pytest, coverage"}
    resolve_dependency_groups(groups, "test")
