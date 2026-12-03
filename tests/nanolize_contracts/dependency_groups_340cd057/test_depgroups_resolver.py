"""Tests of ``packaging.dependency_groups.DependencyGroupResolver``."""

from __future__ import annotations

from typing import Any

import pytest

from packaging.dependency_groups import (
    CyclicDependencyGroup,
    DependencyGroupInclude,
    DependencyGroupResolver,
    DuplicateGroupNames,
    InvalidDependencyGroupObject,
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


def described(group: ExceptionGroup) -> list[tuple[str, str]]:
    return [(kind(error), str(error)) for error in group.exceptions]


def parsed(
    items: tuple[Requirement | DependencyGroupInclude, ...],
) -> list[tuple[str, str]]:
    """What a lookup gave: the kind of each element and its text, in order."""
    result: list[tuple[str, str]] = []
    for item in items:
        if isinstance(item, DependencyGroupInclude):
            result.append(("include", item.include_group))
        else:
            assert isinstance(item, Requirement)
            result.append(("requirement", str(item)))
    return result


def lookup_failure(resolver: DependencyGroupResolver, group: str) -> ExceptionGroup:
    with pytest.raises(ExceptionGroup) as excinfo:
        resolver.lookup(group)
    return excinfo.value


def resolve_failure(resolver: DependencyGroupResolver, group: str) -> ExceptionGroup:
    with pytest.raises(ExceptionGroup) as excinfo:
        resolver.resolve(group)
    return excinfo.value


# ---------------------------------------------------------------------------
# construction
# ---------------------------------------------------------------------------


def test_constructor_rejects_names_that_normalize_to_the_same_group() -> None:
    groups = {"test": ["pytest"], "Test": ["pytest", "coverage"]}
    with pytest.raises(ExceptionGroup) as excinfo:
        DependencyGroupResolver(groups)
    assert excinfo.value.message == "[dependency-groups] data was invalid"
    assert described(excinfo.value) == [
        ("duplicate", "Duplicate dependency group names: test (test, Test)")
    ]


def test_constructor_reports_each_set_of_duplicates_once() -> None:
    groups: dict[str, list[str]] = {
        "x.y": [],
        "t": [],
        "x_y": [],
        "T": [],
        "X-Y": [],
        "alone": [],
    }
    with pytest.raises(ExceptionGroup) as excinfo:
        DependencyGroupResolver(groups)
    assert excinfo.value.message == "[dependency-groups] data was invalid"
    assert described(excinfo.value) == [
        ("duplicate", "Duplicate dependency group names: x-y (x.y, x_y, X-Y)"),
        ("duplicate", "Duplicate dependency group names: t (t, T)"),
    ]


def test_constructor_does_not_check_the_content_of_groups() -> None:
    groups: Any = {
        "string": "pytest",
        "number": 5,
        "broken": [{}],
        "loop": [{"include-group": "loop"}],
        "good": ["pytest"],
    }
    resolver = DependencyGroupResolver(groups)
    # the bad data only fails once it is asked for
    assert [str(item) for item in resolver.resolve("good")] == ["pytest"]
    error = lookup_failure(resolver, "string")
    assert described(error) == [
        ("type", "Dependency group 'string' contained a string rather than a list.")
    ]


def test_resolver_of_empty_table_knows_no_group() -> None:
    resolver = DependencyGroupResolver({})
    error = lookup_failure(resolver, "any")
    assert error.message == "[dependency-groups] data for 'any' was malformed"
    assert described(error) == [("lookup", "Dependency group 'any' not found")]
    error = resolve_failure(resolver, "any")
    assert error.message == "[dependency-groups] data for 'any' was malformed"
    assert described(error) == [("lookup", "Dependency group 'any' not found")]


# ---------------------------------------------------------------------------
# lookup
# ---------------------------------------------------------------------------


def test_lookup_gives_requirements_and_includes_in_order() -> None:
    groups = {
        "test": ["pytest>=7", {"include-group": "runtime"}, "coverage"],
        "runtime": ["click"],
    }
    resolver = DependencyGroupResolver(groups)
    result = resolver.lookup("test")
    assert isinstance(result, tuple)
    assert parsed(result) == [
        ("requirement", "pytest>=7"),
        ("include", "runtime"),
        ("requirement", "coverage"),
    ]
    first = result[0]
    assert isinstance(first, Requirement)
    assert first.name == "pytest"
    assert first == Requirement("pytest>=7")
    assert repr(result[1]) == "DependencyGroupInclude('runtime')"


def test_lookup_of_empty_group_is_empty_tuple() -> None:
    resolver = DependencyGroupResolver({"empty": []})
    result = resolver.lookup("empty")
    assert isinstance(result, tuple)
    assert result == ()


def test_lookup_normalizes_the_requested_name() -> None:
    resolver = DependencyGroupResolver({"Foo__Bar": ["pytest"], "test": ["click"]})
    assert parsed(resolver.lookup("foo-bar")) == [("requirement", "pytest")]
    assert parsed(resolver.lookup("FOO.bar")) == [("requirement", "pytest")]
    assert parsed(resolver.lookup("Test")) == [("requirement", "click")]


def test_lookup_keeps_the_include_name_as_written() -> None:
    groups = {"test": [{"include-group": "Run.Time"}], "run_time": ["click"]}
    resolver = DependencyGroupResolver(groups)
    assert parsed(resolver.lookup("test")) == [("include", "Run.Time")]


def test_lookup_does_not_follow_includes() -> None:
    groups = {
        "group1": [{"include-group": "group2"}],
        "group2": [{"include-group": "group1"}],
        "dangling": ["x", {"include-group": "nowhere"}],
        "self": [{"include-group": "self"}],
    }
    resolver = DependencyGroupResolver(groups)
    assert parsed(resolver.lookup("group1")) == [("include", "group2")]
    assert parsed(resolver.lookup("group2")) == [("include", "group1")]
    assert parsed(resolver.lookup("dangling")) == [
        ("requirement", "x"),
        ("include", "nowhere"),
    ]
    assert parsed(resolver.lookup("self")) == [("include", "self")]


def test_lookup_does_not_report_errors_of_included_groups() -> None:
    groups: Any = {"outer": ["a", {"include-group": "inner"}], "inner": "oops"}
    resolver = DependencyGroupResolver(groups)
    assert parsed(resolver.lookup("outer")) == [
        ("requirement", "a"),
        ("include", "inner"),
    ]
    error = resolve_failure(resolver, "outer")
    assert error.message == "[dependency-groups] data for 'outer' was malformed"
    assert described(error) == [
        ("type", "Dependency group 'inner' contained a string rather than a list.")
    ]


def test_lookup_of_unknown_group_names_it_normalized() -> None:
    resolver = DependencyGroupResolver({"test": ["pytest"]})
    error = lookup_failure(resolver, "No_Such.Group")
    assert error.message == (
        "[dependency-groups] data for 'no-such-group' was malformed"
    )
    assert described(error) == [
        ("lookup", "Dependency group 'no-such-group' not found")
    ]


def test_lookup_reports_every_bad_item_of_the_group() -> None:
    groups: Any = {
        "test": ["ok", {}, 5, {"include-group": 7}, {"include-group": "fine"}],
        "fine": [],
    }
    resolver = DependencyGroupResolver(groups)
    error = lookup_failure(resolver, "test")
    assert error.message == "[dependency-groups] data for 'test' was malformed"
    assert described(error) == [
        ("object", "Invalid dependency group item: {}"),
        ("type", "Invalid dependency group item: 5"),
        (
            "type",
            "Dependency group include-group value is not a string: "
            "{'include-group': 7}",
        ),
    ]


@pytest.mark.parametrize(
    ("item", "expected"),
    [
        ({}, ("object", "Invalid dependency group item: {}")),
        (
            {"include-group": 5},
            (
                "type",
                "Dependency group include-group value is not a string: "
                "{'include-group': 5}",
            ),
        ),
        (3.5, ("type", "Invalid dependency group item: 3.5")),
    ],
)
def test_lookup_of_malformed_group_fails_the_same_way_every_time(
    item: object, expected: tuple[str, str]
) -> None:
    groups: Any = {"test": [item], "good": ["pytest"]}
    resolver = DependencyGroupResolver(groups)
    for _ in range(3):
        error = lookup_failure(resolver, "test")
        assert error.message == "[dependency-groups] data for 'test' was malformed"
        assert described(error) == [expected]
    # and the failure leaves the resolver usable
    assert parsed(resolver.lookup("good")) == [("requirement", "pytest")]


def test_repeated_lookup_gives_the_same_parse() -> None:
    groups = {"test": ["pytest", {"include-group": "runtime"}], "runtime": ["click"]}
    resolver = DependencyGroupResolver(groups)
    first = resolver.lookup("test")
    second = resolver.lookup("TEST")
    assert parsed(first) == [("requirement", "pytest"), ("include", "runtime")]
    assert parsed(second) == parsed(first)
    assert len(second) == 2


def test_lookup_result_is_kept_when_the_data_changes_afterwards() -> None:
    test_group: list[Any] = [{"include-group": "runtime"}]
    groups = {"test": test_group, "runtime": ["click"]}
    resolver = DependencyGroupResolver(groups)
    assert parsed(resolver.lookup("test")) == [("include", "runtime")]

    test_group.append("pytest")
    test_group.append({})

    # the resolver that already parsed the group answers as before
    assert parsed(resolver.lookup("test")) == [("include", "runtime")]
    # a resolver made after the change reads the changed data
    error = lookup_failure(DependencyGroupResolver(groups), "test")
    assert described(error) == [("object", "Invalid dependency group item: {}")]


# ---------------------------------------------------------------------------
# resolve
# ---------------------------------------------------------------------------


def test_resolve_gives_requirement_objects_with_includes_expanded() -> None:
    groups = {
        "test": ["pytest>=7", {"include-group": "coverage"}, "attrs"],
        "coverage": ["coverage[toml]"],
    }
    resolver = DependencyGroupResolver(groups)
    result = resolver.resolve("test")
    assert isinstance(result, tuple)
    assert all(isinstance(item, Requirement) for item in result)
    assert [str(item) for item in result] == ["pytest>=7", "coverage[toml]", "attrs"]
    assert result == (
        Requirement("pytest>=7"),
        Requirement("coverage[toml]"),
        Requirement("attrs"),
    )
    assert [item.name for item in result] == ["pytest", "coverage", "attrs"]
    assert resolver.resolve("coverage") == (Requirement("coverage[toml]"),)


def test_resolve_of_empty_group_is_empty_tuple() -> None:
    resolver = DependencyGroupResolver({"empty": [], "outer": [{"include-group": "empty"}]})
    result = resolver.resolve("empty")
    assert isinstance(result, tuple)
    assert result == ()
    assert resolver.resolve("outer") == ()


@pytest.mark.parametrize("declared", ["foo-bar", "foo_bar", "foo..bar"])
@pytest.mark.parametrize("used", ["foo-bar", "foo_bar", "foo..bar", "FOO.Bar"])
def test_resolve_normalizes_requested_and_included_names(
    declared: str, used: str
) -> None:
    groups = {declared: ["spam"], "eggs": [{"include-group": used}]}
    resolver = DependencyGroupResolver(groups)
    assert [str(item) for item in resolver.resolve("eggs")] == ["spam"]
    assert [str(item) for item in resolver.resolve(used)] == ["spam"]


def test_resolve_repeats_a_group_that_is_included_on_several_paths() -> None:
    groups = {
        "root": [
            {"include-group": "mid1"},
            {"include-group": "mid2"},
            {"include-group": "mid3"},
            {"include-group": "mid4"},
        ],
        "mid1": [{"include-group": "contract"}],
        "mid2": [{"include-group": "contract"}],
        "mid3": [{"include-group": "contract"}],
        "mid4": [{"include-group": "contract"}],
        "contract": [{"include-group": "leaf"}],
        "leaf": ["attrs"],
    }
    resolver = DependencyGroupResolver(groups)
    resolved = resolver.resolve("root")
    assert [str(item) for item in resolved] == ["attrs"] * 4
    assert [str(item) for item in resolver.resolve("mid3")] == ["attrs"]
    assert [str(item) for item in resolver.resolve("leaf")] == ["attrs"]


def test_repeated_resolve_gives_an_equal_result() -> None:
    groups = {"test": ["pytest", {"include-group": "runtime"}], "runtime": ["click"]}
    resolver = DependencyGroupResolver(groups)
    first = resolver.resolve("test")
    second = resolver.resolve("test")
    third = resolver.resolve("Test")
    assert [str(item) for item in first] == ["pytest", "click"]
    assert second == first
    assert third == first


def test_lookup_and_resolve_agree_in_either_order() -> None:
    groups = {"test": ["pytest", {"include-group": "runtime"}], "runtime": ["click"]}

    lookup_first = DependencyGroupResolver(groups)
    assert parsed(lookup_first.lookup("test")) == [
        ("requirement", "pytest"),
        ("include", "runtime"),
    ]
    assert [str(item) for item in lookup_first.resolve("test")] == ["pytest", "click"]

    resolve_first = DependencyGroupResolver(groups)
    assert [str(item) for item in resolve_first.resolve("test")] == ["pytest", "click"]
    assert parsed(resolve_first.lookup("test")) == [
        ("requirement", "pytest"),
        ("include", "runtime"),
    ]
    assert parsed(resolve_first.lookup("runtime")) == [("requirement", "click")]


def test_resolved_group_is_not_read_again_when_the_data_changes() -> None:
    runtime: list[Any] = ["click"]
    test_group: list[Any] = [{"include-group": "runtime"}]
    groups = {"test": test_group, "runtime": runtime}
    resolver = DependencyGroupResolver(groups)
    assert [str(item) for item in resolver.resolve("test")] == ["click"]

    runtime.append({})
    test_group.append({"include-group": "test"})

    # the results the resolver already has are served as they were
    assert [str(item) for item in resolver.resolve("test")] == ["click"]
    assert [str(item) for item in resolver.resolve("runtime")] == ["click"]
    assert parsed(resolver.lookup("runtime")) == [("requirement", "click")]

    # a resolver made after the change sees both problems
    error = resolve_failure(DependencyGroupResolver(groups), "test")
    assert described(error) == [
        ("object", "Invalid dependency group item: {}"),
        (
            "cyclic",
            "Cyclic dependency group include while resolving test: "
            "test includes itself",
        ),
    ]


def test_resolve_failure_is_raised_again_on_every_call() -> None:
    groups = {
        "group1": [{"include-group": "group2"}],
        "group2": [{"include-group": "group1"}],
    }
    resolver = DependencyGroupResolver(groups)
    for _ in range(3):
        error = resolve_failure(resolver, "group1")
        assert error.message == "[dependency-groups] data for 'group1' was malformed"
        assert described(error) == [
            (
                "cyclic",
                "Cyclic dependency group include while resolving group1: "
                "group1 -> group2, group2 -> group1",
            )
        ]


def test_cycle_is_described_from_the_group_of_the_current_call() -> None:
    groups = {"a": [{"include-group": "b"}], "b": [{"include-group": "a"}]}
    resolver = DependencyGroupResolver(groups)
    first = resolve_failure(resolver, "a")
    assert first.message == "[dependency-groups] data for 'a' was malformed"
    assert described(first) == [
        ("cyclic", "Cyclic dependency group include while resolving a: a -> b, b -> a")
    ]
    second = resolve_failure(resolver, "b")
    assert second.message == "[dependency-groups] data for 'b' was malformed"
    assert described(second) == [
        ("cyclic", "Cyclic dependency group include while resolving b: b -> a, a -> b")
    ]


def test_failed_resolve_leaves_valid_groups_resolvable() -> None:
    groups: Any = {
        "root": [{"include-group": "good"}, {"include-group": "bad"}],
        "good": ["click", {"include-group": "base"}],
        "base": ["attrs"],
        "bad": [{"unknown": "key"}],
    }
    resolver = DependencyGroupResolver(groups)

    error = resolve_failure(resolver, "root")
    assert error.message == "[dependency-groups] data for 'root' was malformed"
    assert described(error) == [
        ("object", "Invalid dependency group item: {'unknown': 'key'}")
    ]

    # groups that were visited by the failed call still resolve on their own
    assert [str(item) for item in resolver.resolve("good")] == ["click", "attrs"]
    assert [str(item) for item in resolver.resolve("base")] == ["attrs"]

    # and the failing ones fail again, each under its own name
    again = resolve_failure(resolver, "root")
    assert again.message == "[dependency-groups] data for 'root' was malformed"
    assert described(again) == described(error)
    assert len(again.exceptions) == 1
    bad = resolve_failure(resolver, "bad")
    assert bad.message == "[dependency-groups] data for 'bad' was malformed"
    assert described(bad) == described(error)


def test_resolve_after_failed_lookup_reports_the_same_problem() -> None:
    groups: Any = {"test": ["pytest", 5]}
    resolver = DependencyGroupResolver(groups)
    looked_up = lookup_failure(resolver, "test")
    resolved = resolve_failure(resolver, "test")
    assert looked_up.message == "[dependency-groups] data for 'test' was malformed"
    assert resolved.message == "[dependency-groups] data for 'test' was malformed"
    assert described(looked_up) == [("type", "Invalid dependency group item: 5")]
    assert described(resolved) == [("type", "Invalid dependency group item: 5")]


def test_one_resolver_serves_many_groups() -> None:
    groups = {
        "test": ["pytest", {"include-group": "base"}],
        "docs": ["furo", {"include-group": "base"}],
        "base": ["attrs"],
        "dev": [{"include-group": "test"}, {"include-group": "docs"}],
    }
    resolver = DependencyGroupResolver(groups)
    assert [str(item) for item in resolver.resolve("base")] == ["attrs"]
    assert [str(item) for item in resolver.resolve("dev")] == [
        "pytest",
        "attrs",
        "furo",
        "attrs",
    ]
    assert [str(item) for item in resolver.resolve("docs")] == ["furo", "attrs"]
    assert [str(item) for item in resolver.resolve("test")] == ["pytest", "attrs"]


# ---------------------------------------------------------------------------
# the inner resolution step
# ---------------------------------------------------------------------------


def test_inner_resolve_serves_groups_that_resolve_has_accepted() -> None:
    groups = {
        "root": ["pytest", {"include-group": "contract"}],
        "contract": [{"include-group": "leaf"}],
        "leaf": ["attrs", "click"],
    }
    resolver = DependencyGroupResolver(groups)
    resolved = resolver.resolve("root")
    assert [str(item) for item in resolved] == ["pytest", "attrs", "click"]

    leaf = DependencyGroupResolver._resolve(resolver, "leaf")
    assert isinstance(leaf, tuple)
    assert leaf == (Requirement("attrs"), Requirement("click"))
    assert DependencyGroupResolver._resolve(resolver, "contract") == leaf
    assert DependencyGroupResolver._resolve(resolver, "root") == resolved
    assert resolver.resolve("leaf") == leaf
