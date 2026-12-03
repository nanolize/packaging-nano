"""Scenarios of ``packaging.dependency_groups``: edges of the input and call sequences."""

from __future__ import annotations

import collections
from typing import Any

from packaging.dependency_groups import (
    CyclicDependencyGroup,
    DependencyGroupInclude,
    DependencyGroupResolver,
    DuplicateGroupNames,
    InvalidDependencyGroupObject,
    resolve_dependency_groups,
)
from packaging.errors import ExceptionGroup
from packaging.requirements import InvalidRequirement, Requirement

KINDS: tuple[tuple[str, type[Exception]], ...] = (
    ("CyclicDependencyGroup", CyclicDependencyGroup),
    ("DuplicateGroupNames", DuplicateGroupNames),
    ("InvalidDependencyGroupObject", InvalidDependencyGroupObject),
    ("InvalidRequirement", InvalidRequirement),
    ("TypeError", TypeError),
    ("LookupError", LookupError),
)


def error_entry(error: Exception) -> list[str]:
    for label, cls in KINDS:
        if isinstance(error, cls):
            if label == "InvalidRequirement":
                # the wording belongs to the requirement parser
                return [label]
            return [label, str(error)]
    return ["other"]


def failed(group: ExceptionGroup) -> dict[str, Any]:
    return {
        "message": group.message,
        "errors": [error_entry(error) for error in group.exceptions],
    }


def functional(groups: Any, *names: str) -> Any:
    try:
        return list(resolve_dependency_groups(groups, *names))
    except ExceptionGroup as group:
        return failed(group)


def looked_up(resolver: DependencyGroupResolver, name: str) -> Any:
    try:
        items = resolver.lookup(name)
    except ExceptionGroup as group:
        return failed(group)
    result: list[str] = []
    for item in items:
        if isinstance(item, Requirement):
            result.append("requirement " + str(item))
        else:
            result.append(repr(item))
    return result


def resolved(resolver: DependencyGroupResolver, name: str) -> Any:
    try:
        return [str(item) for item in resolver.resolve(name)]
    except ExceptionGroup as group:
        return failed(group)


# ---------------------------------------------------------------------------
# names
# ---------------------------------------------------------------------------


def scenario_self_include_spelled_differently_from_the_group_name() -> Any:
    return functional({"Group_1": [{"include-group": "GROUP.1"}]}, "group-1")


def scenario_two_group_cycle_with_uppercase_include_names() -> Any:
    groups = {"a": [{"include-group": "B"}], "b": [{"include-group": "A"}]}
    return functional(groups, "A")


def scenario_group_name_with_leading_and_trailing_separators() -> Any:
    groups = {"_foo_": ["a"], "bar": [{"include-group": ".Foo."}]}
    return [
        functional(groups, "-foo-"),
        functional(groups, "bar"),
        functional(groups, "foo"),
    ]


def scenario_empty_group_name_declared_and_requested() -> Any:
    return [functional({"": ["a"]}, ""), functional({"x": ["a"]}, "")]


def scenario_group_name_of_separators_only() -> Any:
    return [functional({"-": ["a"]}, "._."), functional({"-": ["a"]}, "")]


def scenario_group_name_with_spaces_and_other_characters() -> Any:
    groups = {"My Group!": ["a"], "tab\tname": ["b"]}
    return [
        functional(groups, "my group!"),
        functional(groups, "my-group"),
        functional(groups, "TAB\tNAME"),
    ]


def scenario_include_of_empty_name() -> Any:
    return functional({"t": [{"include-group": ""}]}, "t")


def scenario_three_spellings_of_one_name_and_an_unknown_requested_group() -> Any:
    groups: dict[str, list[str]] = {"a.b": [], "A_B": [], "a--b": [], "c": []}
    return functional(groups, "missing")


def scenario_duplicate_names_with_malformed_values() -> Any:
    return functional({"x": "string", "X": 5}, "x")


# ---------------------------------------------------------------------------
# values and items
# ---------------------------------------------------------------------------


def scenario_group_value_is_bytes() -> Any:
    return functional({"t": b"ab"}, "t")


def scenario_group_value_is_empty_string() -> Any:
    return functional({"t": ""}, "t")


def scenario_group_value_is_a_set() -> Any:
    return functional({"t": {"pytest"}}, "t")


def scenario_group_value_is_a_range() -> Any:
    return functional({"t": range(2)}, "t")


def scenario_group_value_is_an_empty_tuple() -> Any:
    return functional({"t": ()}, "t")


def scenario_items_true_and_nested_tuple_and_float() -> Any:
    return functional({"t": [True, ("a", "b"), 1.5]}, "t")


def scenario_include_table_is_an_ordered_dict() -> Any:
    include = collections.OrderedDict([("include-group", "u")])
    return functional({"t": ["a", include], "u": ["b"]}, "t")


def scenario_include_table_with_include_group_as_second_key() -> Any:
    return functional({"t": [{"other": "x", "include-group": "u"}], "u": ["b"]}, "t")


def scenario_include_group_value_is_bytes() -> Any:
    return functional({"t": [{"include-group": b"u"}], "u": ["b"]}, "t")


def scenario_include_group_value_is_a_table() -> Any:
    return functional({"t": [{"include-group": {"include-group": "u"}}]}, "t")


def scenario_empty_string_as_a_requirement() -> Any:
    return functional({"t": ["", "ok", "   "]}, "t")


def scenario_requirements_with_extras_markers_and_urls() -> Any:
    groups = {
        "t": [
            "Foo >= 1.0 ; python_version < '3.11'",
            "bar[b,a]  ==2.*",
            "name @ https://example.com/x.whl",
            "  spaced  ",
        ]
    }
    return functional(groups, "t")


# ---------------------------------------------------------------------------
# includes, cycles and several errors
# ---------------------------------------------------------------------------


def scenario_same_missing_group_included_twice() -> Any:
    groups = {"t": [{"include-group": "gone"}, {"include-group": "gone"}]}
    return functional(groups, "t")


def scenario_two_different_missing_groups_included() -> Any:
    groups = {"t": [{"include-group": "gone"}, "a", {"include-group": "away"}]}
    return functional(groups, "t")


def scenario_group_includes_itself_twice() -> Any:
    groups = {"t": [{"include-group": "t"}, "a", {"include-group": "T"}]}
    return functional(groups, "t")


def scenario_two_cycles_below_one_root() -> Any:
    groups = {
        "root": [{"include-group": "a"}, {"include-group": "c"}],
        "a": [{"include-group": "b"}],
        "b": [{"include-group": "a"}],
        "c": [{"include-group": "d"}],
        "d": [{"include-group": "c"}, {"include-group": "root"}],
    }
    return [functional(groups, "root"), functional(groups, "d")]


def scenario_cycle_entered_from_each_of_three_groups() -> Any:
    groups = {
        "a": [{"include-group": "b"}],
        "b": [{"include-group": "c"}],
        "c": [{"include-group": "a"}],
    }
    return [functional(groups, name) for name in ("a", "b", "c")]


def scenario_cycle_and_valid_requirements_in_one_group() -> Any:
    groups = {
        "a": ["x", {"include-group": "b"}, "y"],
        "b": ["z", {"include-group": "a"}],
        "ok": ["w"],
    }
    return [functional(groups, "ok", "a"), functional(groups, "ok")]


def scenario_malformed_group_included_from_three_places() -> Any:
    groups: Any = {
        "root": [
            {"include-group": "bad"},
            {"include-group": "mid"},
            {"include-group": "bad"},
        ],
        "mid": [{"include-group": "bad"}, 7],
        "bad": [None, {"k": "v"}],
    }
    return functional(groups, "root")


def scenario_invalid_requirement_between_other_errors() -> Any:
    groups: Any = {"t": [{}, "not valid !!", 3, {"include-group": "gone"}]}
    return functional(groups, "t")


def scenario_same_group_requested_three_times() -> Any:
    return functional({"t": ["a", "b"]}, "t", "T", "t")


def scenario_first_of_two_requested_groups_is_malformed() -> Any:
    groups: Any = {"bad": [1], "worse": [2]}
    return functional(groups, "bad", "worse")


# ---------------------------------------------------------------------------
# sequences on one resolver
# ---------------------------------------------------------------------------


def scenario_resolver_lookup_then_resolve_then_lookup() -> Any:
    groups = {
        "test": ["pytest", {"include-group": "Run_Time"}],
        "run-time": ["click>=8", {"include-group": "base"}],
        "base": [],
    }
    resolver = DependencyGroupResolver(groups)
    return [
        looked_up(resolver, "test"),
        resolved(resolver, "test"),
        looked_up(resolver, "RUN.TIME"),
        resolved(resolver, "base"),
        looked_up(resolver, "base"),
    ]


def scenario_resolver_failure_then_other_groups_then_failure_again() -> Any:
    groups: Any = {
        "root": [{"include-group": "good"}, {"include-group": "bad"}],
        "good": ["click"],
        "bad": [5, {"include-group": "root"}],
    }
    resolver = DependencyGroupResolver(groups)
    return [
        resolved(resolver, "root"),
        resolved(resolver, "good"),
        looked_up(resolver, "root"),
        looked_up(resolver, "bad"),
        resolved(resolver, "bad"),
        resolved(resolver, "root"),
    ]


def scenario_resolver_lookup_of_unknown_group_twice_then_known_group() -> Any:
    resolver = DependencyGroupResolver({"known": ["a"]})
    return [
        looked_up(resolver, "Un_Known"),
        looked_up(resolver, "Un_Known"),
        resolved(resolver, "un.known"),
        looked_up(resolver, "known"),
    ]


def scenario_resolver_cycle_resolved_from_each_side_twice() -> Any:
    groups = {"a": [{"include-group": "b"}], "b": [{"include-group": "a"}]}
    resolver = DependencyGroupResolver(groups)
    return [resolved(resolver, name) for name in ("a", "b", "b", "a")]


def scenario_resolver_included_group_extended_after_first_resolve() -> Any:
    base: list[Any] = ["attrs"]
    groups: dict[str, list[Any]] = {"test": [{"include-group": "base"}], "base": base}
    resolver = DependencyGroupResolver(groups)
    before = resolved(resolver, "test")
    base.append("click")
    base.append({})
    return [
        before,
        resolved(resolver, "test"),
        resolved(resolver, "base"),
        looked_up(resolver, "base"),
    ]


def scenario_inner_resolve_after_resolve_of_the_root() -> Any:
    groups = {
        "root": ["pytest", {"include-group": "mid"}],
        "mid": [{"include-group": "leaf"}, "click"],
        "leaf": ["attrs"],
    }
    resolver = DependencyGroupResolver(groups)
    resolver.resolve("root")
    return [
        [str(item) for item in DependencyGroupResolver._resolve(resolver, name)]
        for name in ("leaf", "mid", "root")
    ]


# ---------------------------------------------------------------------------
# the error and include objects
# ---------------------------------------------------------------------------


def scenario_cyclic_error_repr_and_args() -> Any:
    exc = CyclicDependencyGroup("root", "inner", "outer")
    return [repr(exc), list(exc.args), str(exc)]


def scenario_cyclic_error_with_empty_names() -> Any:
    return [
        str(CyclicDependencyGroup("", "", "")),
        str(CyclicDependencyGroup("", "a", "")),
    ]


def scenario_cyclic_error_reduce_arguments() -> Any:
    exc = CyclicDependencyGroup("root", "inner", "outer")
    cls, args = exc.__reduce__()
    return [cls.__name__, list(args)]


def scenario_cyclic_error_fields_from_a_three_group_cycle() -> Any:
    groups = {
        "a": [{"include-group": "b"}],
        "b": [{"include-group": "C"}],
        "c": [{"include-group": "A"}],
    }
    try:
        resolve_dependency_groups(groups, "a")
    except ExceptionGroup as group:
        return [
            [error.requested_group, error.group, error.include_group]
            for error in group.exceptions
            if isinstance(error, CyclicDependencyGroup)
        ]
    return None


def scenario_include_repr_of_names_with_quotes_and_unicode() -> Any:
    return [
        repr(DependencyGroupInclude("it's")),
        repr(DependencyGroupInclude('say "hi"')),
        repr(DependencyGroupInclude("café")),
        repr(DependencyGroupInclude("")),
    ]


def scenario_include_repr_of_a_name_that_is_not_a_string() -> Any:
    name: Any = 5
    include = DependencyGroupInclude(name)
    return [repr(include), include.include_group]
