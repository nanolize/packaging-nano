"""Tests of ``packaging.dependency_groups.resolve_dependency_groups``."""

from __future__ import annotations

import types
from typing import Any

import pytest

from packaging.dependency_groups import (
    CyclicDependencyGroup,
    DuplicateGroupNames,
    InvalidDependencyGroupObject,
    resolve_dependency_groups,
)
from packaging.errors import ExceptionGroup
from packaging.requirements import InvalidRequirement, Requirement

KINDS: tuple[tuple[str, type[Exception]], ...] = (
    ("cyclic", CyclicDependencyGroup),
    ("duplicate", DuplicateGroupNames),
    ("object", InvalidDependencyGroupObject),
    ("requirement", InvalidRequirement),
    ("type", TypeError),
    ("lookup", LookupError),
)


def kind(error: Exception) -> str:
    for label, cls in KINDS:
        if isinstance(error, cls):
            return label
    return "other"


def kinds(group: ExceptionGroup) -> list[str]:
    return [kind(error) for error in group.exceptions]


def described(group: ExceptionGroup) -> list[tuple[str, str]]:
    return [(kind(error), str(error)) for error in group.exceptions]


def failure(groups: Any, *names: str) -> ExceptionGroup:
    with pytest.raises(ExceptionGroup) as excinfo:
        resolve_dependency_groups(groups, *names)
    return excinfo.value


# ---------------------------------------------------------------------------
# successful resolution
# ---------------------------------------------------------------------------


def test_plain_group_gives_its_requirements_as_strings_in_order() -> None:
    groups = {"test": ["pytest", "coverage", "attrs"], "docs": ["furo"]}
    result = resolve_dependency_groups(groups, "test")
    assert isinstance(result, tuple)
    assert result == ("pytest", "coverage", "attrs")
    assert resolve_dependency_groups(groups, "docs") == ("furo",)


def test_empty_group_resolves_to_empty_tuple() -> None:
    result = resolve_dependency_groups({"test": []}, "test")
    assert isinstance(result, tuple)
    assert result == ()


def test_no_requested_group_gives_empty_tuple() -> None:
    assert resolve_dependency_groups({"test": ["pytest"]}) == ()
    assert resolve_dependency_groups({}) == ()


def test_include_is_expanded_at_its_position() -> None:
    groups = {
        "test": ["a", {"include-group": "runtime"}, "b"],
        "runtime": ["c", "d"],
    }
    assert resolve_dependency_groups(groups, "test") == ("a", "c", "d", "b")
    # the included group on its own is unchanged by being included elsewhere
    assert resolve_dependency_groups(groups, "runtime") == ("c", "d")


def test_nested_includes_are_followed_to_the_leaves() -> None:
    groups = {
        "top": ["t", {"include-group": "middle"}],
        "middle": [{"include-group": "bottom"}, "m"],
        "bottom": ["b1", "b2"],
    }
    assert resolve_dependency_groups(groups, "top") == ("t", "b1", "b2", "m")


def test_group_made_of_includes_only_and_of_empty_groups() -> None:
    groups = {
        "all": [{"include-group": "empty"}, {"include-group": "one"}],
        "empty": [],
        "one": ["x"],
        "nothing": [{"include-group": "empty"}, {"include-group": "empty"}],
    }
    assert resolve_dependency_groups(groups, "all") == ("x",)
    assert resolve_dependency_groups(groups, "nothing") == ()


def test_repeated_requirements_and_includes_are_not_deduplicated() -> None:
    groups = {
        "t": ["a", "a", {"include-group": "u"}, {"include-group": "u"}],
        "u": ["a"],
    }
    assert resolve_dependency_groups(groups, "t") == ("a", "a", "a", "a")


def test_diamond_include_repeats_the_shared_group() -> None:
    groups = {
        "root": [{"include-group": "left"}, {"include-group": "right"}],
        "left": ["l", {"include-group": "shared"}],
        "right": [{"include-group": "shared"}, "r"],
        "shared": ["s"],
    }
    assert resolve_dependency_groups(groups, "root") == ("l", "s", "s", "r")


def test_several_groups_are_concatenated_in_the_order_requested() -> None:
    groups = {"t": ["a"], "u": ["b", "c"]}
    assert resolve_dependency_groups(groups, "t", "u") == ("a", "b", "c")
    assert resolve_dependency_groups(groups, "u", "t") == ("b", "c", "a")
    assert resolve_dependency_groups(groups, "u", "t", "u") == (
        "b",
        "c",
        "a",
        "b",
        "c",
    )


def test_requirements_are_rendered_as_requirement_strings() -> None:
    raw = [
        "Foo >= 1.0 ; python_version < '3.11'",
        "bar[extra]==2.*",
        "jsonschema<5",
    ]
    result = resolve_dependency_groups({"t": raw}, "t")
    assert result == (
        'Foo>=1.0; python_version < "3.11"',
        "bar[extra]==2.*",
        "jsonschema<5",
    )
    assert result == tuple(str(Requirement(item)) for item in raw)
    assert all(isinstance(item, str) for item in result)


@pytest.mark.parametrize(
    ("declared", "requested"),
    [
        ("test", "test"),
        ("TEST", "test"),
        ("test", "Test"),
        ("foo-bar", "foo_bar"),
        ("foo_bar", "foo.bar"),
        ("foo..bar", "FOO-BAR"),
        ("Foo__Bar", "FOO.-_bar"),
    ],
)
def test_requested_group_name_is_normalized(declared: str, requested: str) -> None:
    groups = {declared: ["spam"], "other": ["eggs"]}
    assert resolve_dependency_groups(groups, requested) == ("spam",)


@pytest.mark.parametrize("declared", ["foo-bar", "foo_bar", "foo..bar", "FOO.BAR"])
@pytest.mark.parametrize("used", ["foo-bar", "foo_bar", "foo..bar", "Foo-Bar"])
def test_include_group_name_is_normalized(declared: str, used: str) -> None:
    groups = {declared: ["spam"], "eggs": ["ham", {"include-group": used}]}
    assert resolve_dependency_groups(groups, "eggs") == ("ham", "spam")


def test_names_that_differ_after_normalization_are_different_groups() -> None:
    groups = {"foo-bar": ["a"], "foobar": ["b"]}
    assert resolve_dependency_groups(groups, "foo_bar") == ("a",)
    assert resolve_dependency_groups(groups, "FooBar") == ("b",)


def test_other_sequence_and_mapping_types_are_accepted() -> None:
    include = types.MappingProxyType({"include-group": "u"})
    groups = types.MappingProxyType({"t": ("a", include), "u": ("b",)})
    assert resolve_dependency_groups(groups, "t") == ("a", "b")


def test_invalid_groups_that_are_not_reached_do_not_matter() -> None:
    groups: Any = {
        "good": ["a", {"include-group": "fine"}],
        "fine": ["b"],
        "string": "pytest",
        "number": 101,
        "broken": [{}, "not a valid requirement !!"],
        "loop": [{"include-group": "loop"}],
        "dangling": [{"include-group": "nowhere"}],
    }
    assert resolve_dependency_groups(groups, "good") == ("a", "b")
    assert resolve_dependency_groups(groups, "fine", "good") == ("b", "a", "b")


# ---------------------------------------------------------------------------
# unknown groups
# ---------------------------------------------------------------------------


def test_unknown_group_is_reported_as_lookup_error_in_a_group() -> None:
    error = failure({"test": ["pytest"]}, "testing")
    assert error.message == "[dependency-groups] data for 'testing' was malformed"
    assert described(error) == [("lookup", "Dependency group 'testing' not found")]


def test_unknown_group_in_empty_table() -> None:
    error = failure({}, "x")
    assert error.message == "[dependency-groups] data for 'x' was malformed"
    assert described(error) == [("lookup", "Dependency group 'x' not found")]


def test_unknown_group_is_named_in_normalized_form() -> None:
    error = failure({"Foo__Bar": ["a"]}, "Foo.Baz")
    assert error.message == "[dependency-groups] data for 'foo-baz' was malformed"
    assert described(error) == [("lookup", "Dependency group 'foo-baz' not found")]


def test_include_of_unknown_group_is_reported_for_the_requested_group() -> None:
    error = failure({"t": ["a", {"include-group": "missing"}]}, "t")
    assert error.message == "[dependency-groups] data for 't' was malformed"
    assert described(error) == [("lookup", "Dependency group 'missing' not found")]


def test_unknown_group_after_a_valid_one_fails_the_whole_call() -> None:
    error = failure({"t": ["a"]}, "t", "missing", "t")
    assert error.message == "[dependency-groups] data for 'missing' was malformed"
    assert described(error) == [("lookup", "Dependency group 'missing' not found")]


# ---------------------------------------------------------------------------
# duplicate names
# ---------------------------------------------------------------------------


def test_duplicate_normalized_names_are_rejected() -> None:
    error = failure({"test": ["pytest"], "TEST": ["nose2"]}, "test")
    assert error.message == "[dependency-groups] data was invalid"
    assert described(error) == [
        ("duplicate", "Duplicate dependency group names: test (test, TEST)")
    ]
    assert isinstance(error.exceptions[0], ValueError)


def test_every_set_of_duplicate_names_is_reported() -> None:
    groups: dict[str, list[str]] = {
        "t": ["a"],
        "T": ["b"],
        "x.y": [],
        "single": [],
        "x_y": [],
        "X-Y": [],
    }
    error = failure(groups, "single")
    assert error.message == "[dependency-groups] data was invalid"
    assert described(error) == [
        ("duplicate", "Duplicate dependency group names: t (t, T)"),
        ("duplicate", "Duplicate dependency group names: x-y (x.y, x_y, X-Y)"),
    ]


def test_duplicate_names_are_rejected_without_a_requested_group() -> None:
    error = failure({"a_b": [], "a-b": []})
    assert error.message == "[dependency-groups] data was invalid"
    assert described(error) == [
        ("duplicate", "Duplicate dependency group names: a-b (a_b, a-b)")
    ]


# ---------------------------------------------------------------------------
# malformed group data
# ---------------------------------------------------------------------------


def test_group_that_is_a_string_is_rejected() -> None:
    error = failure({"test": "pytest, coverage"}, "test")
    assert error.message == "[dependency-groups] data for 'test' was malformed"
    assert described(error) == [
        ("type", "Dependency group 'test' contained a string rather than a list.")
    ]


@pytest.mark.parametrize("value", [101, None, {"pytest": "1"}, 1.5])
def test_group_that_is_not_a_sequence_is_rejected(value: object) -> None:
    error = failure({"test": value}, "test")
    assert error.message == "[dependency-groups] data for 'test' was malformed"
    assert described(error) == [
        ("type", "Dependency group 'test' is not a sequence type.")
    ]


def test_malformed_group_is_named_in_normalized_form() -> None:
    error = failure({"My_Group": "pytest"}, "MY.GROUP")
    assert error.message == "[dependency-groups] data for 'my-group' was malformed"
    assert described(error) == [
        ("type", "Dependency group 'my-group' contained a string rather than a list.")
    ]


@pytest.mark.parametrize(
    ("item", "text"),
    [
        ({}, "Invalid dependency group item: {}"),
        ({"foo": "bar"}, "Invalid dependency group item: {'foo': 'bar'}"),
        (
            {"include-group": "testing", "foo": "bar"},
            "Invalid dependency group item: {'include-group': 'testing', 'foo': 'bar'}",
        ),
        (
            {"include_group": "testing"},
            "Invalid dependency group item: {'include_group': 'testing'}",
        ),
    ],
)
def test_table_item_of_unknown_shape_is_rejected(
    item: dict[str, str], text: str
) -> None:
    groups: Any = {"test": [item], "testing": ["x"]}
    error = failure(groups, "test")
    assert error.message == "[dependency-groups] data for 'test' was malformed"
    assert described(error) == [("object", text)]
    assert isinstance(error.exceptions[0], ValueError)


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (5, "{'include-group': 5}"),
        (None, "{'include-group': None}"),
        (["a"], "{'include-group': ['a']}"),
    ],
)
def test_include_group_value_that_is_not_a_string_is_rejected(
    value: object, text: str
) -> None:
    error = failure({"test": [{"include-group": value}]}, "test")
    assert error.message == "[dependency-groups] data for 'test' was malformed"
    assert described(error) == [
        ("type", "Dependency group include-group value is not a string: " + text)
    ]


@pytest.mark.parametrize(
    ("item", "text"),
    [
        (5, "Invalid dependency group item: 5"),
        (None, "Invalid dependency group item: None"),
        (["pytest"], "Invalid dependency group item: ['pytest']"),
        (b"pytest", "Invalid dependency group item: b'pytest'"),
    ],
)
def test_item_that_is_neither_string_nor_table_is_rejected(
    item: object, text: str
) -> None:
    error = failure({"test": ["ok", item]}, "test")
    assert error.message == "[dependency-groups] data for 'test' was malformed"
    assert described(error) == [("type", text)]


def test_invalid_requirement_string_is_collected_in_the_group() -> None:
    error = failure({"a": ["valid", "not a valid requirement !!"]}, "a")
    assert error.message == "[dependency-groups] data for 'a' was malformed"
    assert kinds(error) == ["requirement"]


def test_every_bad_item_of_one_group_is_reported_in_order() -> None:
    groups: Any = {
        "t": [
            5,
            "fine",
            {},
            "not a valid requirement !!",
            {"include-group": 7},
            {"foo": "bar"},
        ]
    }
    error = failure(groups, "t")
    assert error.message == "[dependency-groups] data for 't' was malformed"
    assert kinds(error) == ["type", "object", "requirement", "type", "object"]
    texts = [str(item) for item in error.exceptions]
    assert texts[0] == "Invalid dependency group item: 5"
    assert texts[1] == "Invalid dependency group item: {}"
    assert texts[3] == (
        "Dependency group include-group value is not a string: {'include-group': 7}"
    )
    assert texts[4] == "Invalid dependency group item: {'foo': 'bar'}"


# ---------------------------------------------------------------------------
# cycles
# ---------------------------------------------------------------------------


def test_group_that_includes_itself_is_a_cycle() -> None:
    error = failure({"group1": ["x", {"include-group": "group1"}]}, "group1")
    assert error.message == "[dependency-groups] data for 'group1' was malformed"
    assert described(error) == [
        (
            "cyclic",
            "Cyclic dependency group include while resolving group1: "
            "group1 includes itself",
        )
    ]
    cycle = error.exceptions[0]
    assert isinstance(cycle, CyclicDependencyGroup)
    assert isinstance(cycle, ValueError)
    assert (cycle.requested_group, cycle.group, cycle.include_group) == (
        "group1",
        "group1",
        "group1",
    )


def test_two_groups_that_include_each_other_are_a_cycle() -> None:
    groups = {
        "group1": [{"include-group": "group2"}],
        "group2": [{"include-group": "group1"}],
    }
    error = failure(groups, "group1")
    assert error.message == "[dependency-groups] data for 'group1' was malformed"
    assert described(error) == [
        (
            "cyclic",
            "Cyclic dependency group include while resolving group1: "
            "group1 -> group2, group2 -> group1",
        )
    ]
    cycle = error.exceptions[0]
    assert isinstance(cycle, CyclicDependencyGroup)
    assert (cycle.requested_group, cycle.group, cycle.include_group) == (
        "group1",
        "group2",
        "group1",
    )

    # requested from the other side, the cycle closes at the other group
    other = failure(groups, "group2")
    assert other.message == "[dependency-groups] data for 'group2' was malformed"
    assert described(other) == [
        (
            "cyclic",
            "Cyclic dependency group include while resolving group2: "
            "group2 -> group1, group1 -> group2",
        )
    ]


def test_longer_cycle_names_the_include_that_closes_it() -> None:
    groups = {
        "a": [{"include-group": "b"}],
        "b": [{"include-group": "c"}],
        "c": [{"include-group": "a"}],
    }
    error = failure(groups, "a")
    assert error.message == "[dependency-groups] data for 'a' was malformed"
    assert described(error) == [
        ("cyclic", "Cyclic dependency group include while resolving a: a -> c, c -> a")
    ]
    error = failure(groups, "b")
    assert described(error) == [
        ("cyclic", "Cyclic dependency group include while resolving b: b -> a, a -> b")
    ]


def test_cycle_of_one_hundred_and_one_groups_is_one_error() -> None:
    groups: dict[str, list[dict[str, str]]] = {}
    for i in range(100):
        groups[f"group{i}"] = [{"include-group": f"group{i + 1}"}]
    groups["group100"] = [{"include-group": "group0"}]
    error = failure(groups, "group0")
    assert error.message == "[dependency-groups] data for 'group0' was malformed"
    assert described(error) == [
        (
            "cyclic",
            "Cyclic dependency group include while resolving group0: "
            "group0 -> group100, group100 -> group0",
        )
    ]


def test_cycle_below_the_requested_group_names_the_requested_group() -> None:
    groups = {
        "root": ["x", {"include-group": "group1"}],
        "group1": [{"include-group": "group2"}],
        "group2": [{"include-group": "group1"}],
    }
    error = failure(groups, "root")
    assert error.message == "[dependency-groups] data for 'root' was malformed"
    assert described(error) == [
        (
            "cyclic",
            "Cyclic dependency group include while resolving root: "
            "group1 -> group2, group2 -> group1",
        )
    ]
    cycle = error.exceptions[0]
    assert isinstance(cycle, CyclicDependencyGroup)
    assert (cycle.requested_group, cycle.group, cycle.include_group) == (
        "root",
        "group2",
        "group1",
    )


def test_shared_include_without_a_cycle_is_not_reported_as_one() -> None:
    groups = {
        "root": [{"include-group": "a"}, {"include-group": "b"}],
        "a": [{"include-group": "b"}],
        "b": ["x"],
    }
    assert resolve_dependency_groups(groups, "root") == ("x", "x")


# ---------------------------------------------------------------------------
# several errors at once
# ---------------------------------------------------------------------------


def test_errors_of_all_reachable_groups_are_collected_together() -> None:
    groups: Any = {
        "all": [
            {"include-group": "all-invalid"},
            {"include-group": "all-valid"},
        ],
        "all-valid": [
            {"include-group": "empty"},
            {"include-group": "simple"},
        ],
        "all-invalid": [
            {"include-group": "self-reference"},
            {"include-group": "invalid-object"},
            {"include-group": "invalid-type"},
            {"include-group": "invalid-type"},
        ],
        "self-reference": [{"include-group": "self-reference"}],
        "invalid-object": [{}],
        "invalid-type": "foo",
        "empty": [],
        "simple": ["jsonschema<5"],
    }
    assert resolve_dependency_groups(groups, "all-valid") == ("jsonschema<5",)

    error = failure(groups, "all")
    assert error.message == "[dependency-groups] data for 'all' was malformed"
    assert described(error) == [
        (
            "cyclic",
            "Cyclic dependency group include while resolving all: "
            "self-reference includes itself",
        ),
        ("object", "Invalid dependency group item: {}"),
        (
            "type",
            "Dependency group 'invalid-type' contained a string rather than a list.",
        ),
    ]


def test_bad_requirement_does_not_drop_errors_collected_before_it() -> None:
    groups: Any = {"all": [{}, "this is not a valid requirement!!!"]}
    error = failure(groups, "all")
    assert error.message == "[dependency-groups] data for 'all' was malformed"
    assert kinds(error) == ["object", "requirement"]


def test_group_reached_on_two_paths_reports_its_error_once() -> None:
    groups = {
        "root": [{"include-group": "group1"}, {"include-group": "group2"}],
        "group1": [{"include-group": "err"}],
        "group2": [{"include-group": "err"}],
        "err": ["invalid requirement"],
    }
    error = failure(groups, "root")
    assert error.message == "[dependency-groups] data for 'root' was malformed"
    assert kinds(error) == ["requirement"]


def test_errors_of_later_sibling_includes_are_collected_in_include_order() -> None:
    groups: Any = {
        "root": [{"include-group": "bad"}, {"include-group": "wrapper"}],
        "bad": [{"x": "first"}],
        "wrapper": [{"include-group": "also-bad"}],
        "also-bad": [{"x": "second"}],
    }
    error = failure(groups, "root")
    assert described(error) == [
        ("object", "Invalid dependency group item: {'x': 'first'}"),
        ("object", "Invalid dependency group item: {'x': 'second'}"),
    ]


def test_malformed_group_still_reports_errors_of_its_includes() -> None:
    groups: Any = {
        "root": [
            {"bad": "parent"},
            {"include-group": "child"},
            {"include-group": "child"},
            {"include-group": "missing"},
        ],
        "child": [{"bad": "child"}],
    }
    error = failure(groups, "root")
    assert error.message == "[dependency-groups] data for 'root' was malformed"
    assert described(error) == [
        ("object", "Invalid dependency group item: {'bad': 'parent'}"),
        ("object", "Invalid dependency group item: {'bad': 'child'}"),
        ("lookup", "Dependency group 'missing' not found"),
    ]


def test_malformed_group_still_reports_its_include_cycle() -> None:
    groups: Any = {"root": [{}, {"include-group": "root"}]}
    error = failure(groups, "root")
    assert described(error) == [
        ("object", "Invalid dependency group item: {}"),
        (
            "cyclic",
            "Cyclic dependency group include while resolving root: "
            "root includes itself",
        ),
    ]


def test_failure_of_a_later_requested_group_returns_nothing() -> None:
    groups: Any = {"a": ["x"], "bad": "s"}
    error = failure(groups, "a", "bad")
    assert error.message == "[dependency-groups] data for 'bad' was malformed"
    assert described(error) == [
        ("type", "Dependency group 'bad' contained a string rather than a list.")
    ]
