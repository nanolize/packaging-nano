"""Tests of the error types and of ``DependencyGroupInclude``."""

from __future__ import annotations

import copy
import pickle

import pytest

from packaging.dependency_groups import (
    CyclicDependencyGroup,
    DependencyGroupInclude,
    DependencyGroupResolver,
    DuplicateGroupNames,
    InvalidDependencyGroupObject,
    resolve_dependency_groups,
)
from packaging.errors import ExceptionGroup


class NamedCycle(CyclicDependencyGroup):
    """A subclass, as a caller may define one."""


class NamedInclude(DependencyGroupInclude):
    """A subclass, as a caller may define one."""


# ---------------------------------------------------------------------------
# CyclicDependencyGroup
# ---------------------------------------------------------------------------


def test_cyclic_error_keeps_its_three_names() -> None:
    exc = CyclicDependencyGroup("root", "group2", "group1")
    assert exc.requested_group == "root"
    assert exc.group == "group2"
    assert exc.include_group == "group1"


def test_cyclic_error_message_for_two_groups() -> None:
    exc = CyclicDependencyGroup("root", "group2", "group1")
    assert str(exc) == (
        "Cyclic dependency group include while resolving root: "
        "group1 -> group2, group2 -> group1"
    )
    assert exc.args == (
        "Cyclic dependency group include while resolving root: "
        "group1 -> group2, group2 -> group1",
    )


def test_cyclic_error_message_for_a_group_that_includes_itself() -> None:
    exc = CyclicDependencyGroup("root", "group1", "group1")
    assert str(exc) == (
        "Cyclic dependency group include while resolving root: group1 includes itself"
    )
    assert (exc.requested_group, exc.group, exc.include_group) == (
        "root",
        "group1",
        "group1",
    )


def test_cyclic_error_self_include_depends_only_on_group_and_include() -> None:
    # the requested group being the same as one of the others does not matter
    same_request = CyclicDependencyGroup("a", "a", "b")
    assert str(same_request) == (
        "Cyclic dependency group include while resolving a: b -> a, a -> b"
    )
    all_same = CyclicDependencyGroup("a", "a", "a")
    assert str(all_same) == (
        "Cyclic dependency group include while resolving a: a includes itself"
    )


def test_cyclic_error_accepts_keyword_arguments() -> None:
    exc = CyclicDependencyGroup(requested_group="r", group="g", include_group="i")
    assert (exc.requested_group, exc.group, exc.include_group) == ("r", "g", "i")
    assert str(exc) == "Cyclic dependency group include while resolving r: i -> g, g -> i"


def test_cyclic_error_is_a_value_error() -> None:
    exc = CyclicDependencyGroup("r", "g", "i")
    assert isinstance(exc, ValueError)
    with pytest.raises(ValueError, match="while resolving r: i -> g, g -> i"):
        raise exc


def test_cyclic_error_needs_all_three_names() -> None:
    with pytest.raises(TypeError):
        CyclicDependencyGroup("r", "g")  # type: ignore[call-arg]


def test_cyclic_error_reduce_gives_class_and_constructor_arguments() -> None:
    exc = CyclicDependencyGroup("group1", "group2", "group1")
    assert exc.__reduce__() == (CyclicDependencyGroup, ("group1", "group2", "group1"))


def test_cyclic_error_reduce_of_subclass_names_the_subclass() -> None:
    exc = NamedCycle("r", "g", "g")
    assert exc.__reduce__() == (NamedCycle, ("r", "g", "g"))


@pytest.mark.parametrize("protocol", [0, 2, 4])
@pytest.mark.parametrize(
    "names",
    [("group1", "group2", "group1"), ("root", "self", "self")],
)
def test_cyclic_error_pickle_round_trip(
    names: tuple[str, str, str], protocol: int
) -> None:
    exc = CyclicDependencyGroup(*names)
    restored = pickle.loads(pickle.dumps(exc, protocol))
    assert isinstance(restored, CyclicDependencyGroup)
    assert (restored.requested_group, restored.group, restored.include_group) == names
    assert str(restored) == str(exc)
    assert restored.args == exc.args
    assert str(restored).startswith(
        "Cyclic dependency group include while resolving " + names[0] + ": "
    )


def test_cyclic_error_can_be_copied() -> None:
    exc = CyclicDependencyGroup("root", "group2", "group1")
    for restored in (copy.copy(exc), copy.deepcopy(exc)):
        assert isinstance(restored, CyclicDependencyGroup)
        assert restored.requested_group == "root"
        assert restored.group == "group2"
        assert restored.include_group == "group1"
        assert str(restored) == (
            "Cyclic dependency group include while resolving root: "
            "group1 -> group2, group2 -> group1"
        )


def test_cyclic_error_raised_by_resolution_survives_pickling() -> None:
    groups = {
        "root": [{"include-group": "a"}],
        "a": [{"include-group": "b"}],
        "b": [{"include-group": "a"}],
    }
    with pytest.raises(ExceptionGroup) as excinfo:
        resolve_dependency_groups(groups, "root")
    (raised,) = excinfo.value.exceptions
    assert isinstance(raised, CyclicDependencyGroup)
    assert raised.__reduce__() == (CyclicDependencyGroup, ("root", "b", "a"))
    restored = pickle.loads(pickle.dumps(raised))
    assert isinstance(restored, CyclicDependencyGroup)
    assert (restored.requested_group, restored.group, restored.include_group) == (
        "root",
        "b",
        "a",
    )
    assert str(restored) == (
        "Cyclic dependency group include while resolving root: a -> b, b -> a"
    )


# ---------------------------------------------------------------------------
# DuplicateGroupNames and InvalidDependencyGroupObject
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "error_class",
    [DuplicateGroupNames, InvalidDependencyGroupObject, CyclicDependencyGroup],
)
def test_error_types_are_value_errors(error_class: type[Exception]) -> None:
    assert issubclass(error_class, ValueError)


def test_error_types_are_distinct() -> None:
    assert not issubclass(DuplicateGroupNames, InvalidDependencyGroupObject)
    assert not issubclass(InvalidDependencyGroupObject, DuplicateGroupNames)
    assert not issubclass(DuplicateGroupNames, CyclicDependencyGroup)
    assert not issubclass(InvalidDependencyGroupObject, CyclicDependencyGroup)
    assert not issubclass(CyclicDependencyGroup, DuplicateGroupNames)
    assert not issubclass(CyclicDependencyGroup, InvalidDependencyGroupObject)


def test_duplicate_group_names_carries_its_message() -> None:
    exc = DuplicateGroupNames("Duplicate dependency group names: a (a, A)")
    assert str(exc) == "Duplicate dependency group names: a (a, A)"
    assert exc.args == ("Duplicate dependency group names: a (a, A)",)
    with pytest.raises(ValueError, match=r"a \(a, A\)"):
        raise exc


def test_invalid_dependency_group_object_carries_its_message() -> None:
    exc = InvalidDependencyGroupObject("Invalid dependency group item: {}")
    assert str(exc) == "Invalid dependency group item: {}"
    assert exc.args == ("Invalid dependency group item: {}",)
    with pytest.raises(ValueError, match="Invalid dependency group item"):
        raise exc


def test_resolution_raises_the_public_error_types() -> None:
    with pytest.raises(ExceptionGroup) as duplicate:
        DependencyGroupResolver({"a": [], "A": []})
    (first,) = duplicate.value.exceptions
    assert isinstance(first, DuplicateGroupNames)
    assert first.args == ("Duplicate dependency group names: a (a, A)",)

    with pytest.raises(ExceptionGroup) as invalid:
        DependencyGroupResolver({"a": [{"bad": "x"}]}).lookup("a")
    (second,) = invalid.value.exceptions
    assert isinstance(second, InvalidDependencyGroupObject)
    assert second.args == ("Invalid dependency group item: {'bad': 'x'}",)


# ---------------------------------------------------------------------------
# DependencyGroupInclude
# ---------------------------------------------------------------------------


def test_include_keeps_the_group_name() -> None:
    assert DependencyGroupInclude("test").include_group == "test"
    assert DependencyGroupInclude(include_group="Run.Time").include_group == "Run.Time"


def test_include_needs_a_group_name() -> None:
    with pytest.raises(TypeError):
        DependencyGroupInclude()  # type: ignore[call-arg]


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("test", "DependencyGroupInclude('test')"),
        ("", "DependencyGroupInclude('')"),
        ("Foo_Bar.baz", "DependencyGroupInclude('Foo_Bar.baz')"),
        ("it's", 'DependencyGroupInclude("it\'s")'),
        ("a\nb", "DependencyGroupInclude('a\\nb')"),
    ],
)
def test_include_repr_shows_class_and_quoted_name(name: str, expected: str) -> None:
    assert repr(DependencyGroupInclude(name)) == expected


def test_include_repr_of_subclass_uses_the_subclass_name() -> None:
    include = NamedInclude("test")
    assert include.include_group == "test"
    assert repr(include) == "NamedInclude('test')"


def test_include_from_lookup_has_the_documented_repr() -> None:
    groups = {"test": ["pytest", {"include-group": "coverage"}], "coverage": ["coverage"]}
    resolver = DependencyGroupResolver(groups)
    include = resolver.lookup("test")[1]
    assert isinstance(include, DependencyGroupInclude)
    assert include.include_group == "coverage"
    assert repr(include) == "DependencyGroupInclude('coverage')"
