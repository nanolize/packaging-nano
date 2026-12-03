# ruff: noqa: INP001
"""Behavior of ``packaging.markers`` through its public names."""

from __future__ import annotations

import copy
import os
import re
import sys
from typing import Any, cast, get_args, get_type_hints

import pytest

from packaging.markers import (
    Environment,
    EvaluateContext,
    InvalidMarker,
    Marker,
    UndefinedComparison,
    UndefinedEnvironmentName,
    _cached_default_environment,
    default_environment,
    prepare_environment,
)

ENVIRONMENT_KEYS = {
    "implementation_name",
    "implementation_version",
    "os_name",
    "platform_machine",
    "platform_release",
    "platform_system",
    "platform_version",
    "python_full_version",
    "platform_python_implementation",
    "python_version",
    "sys_platform",
}

FIXED_ENVIRONMENT = {
    "implementation_name": "cpython",
    "implementation_version": "3.11.4",
    "os_name": "posix",
    "platform_machine": "x86_64",
    "platform_release": "6.8.0-1019-oracle",
    "platform_system": "Linux",
    "platform_version": "#1 SMP",
    "python_full_version": "3.11.4",
    "platform_python_implementation": "CPython",
    "python_version": "3.11",
    "sys_platform": "linux",
}


class TestExceptions:
    def test_base_classes(self) -> None:
        assert issubclass(InvalidMarker, ValueError)
        assert issubclass(UndefinedComparison, ValueError)
        assert issubclass(UndefinedEnvironmentName, KeyError)
        assert not issubclass(UndefinedEnvironmentName, ValueError)

    @pytest.mark.parametrize(
        ("text", "message"),
        [
            ("", "Expected a marker variable or quoted string\n    \n    ^"),
            (
                "os_name",
                "Expected marker operator, one of <=, <, !=, ==, >=, >, ~=, ===, "
                "in, not in\n    os_name\n           ^",
            ),
            (
                "os_name == 'a' and",
                "Expected a marker variable or quoted string\n"
                "    os_name == 'a' and\n"
                "                      ^",
            ),
            (
                "'a' == 'b' extra",
                "Expected end of marker expression\n"
                "    'a' == 'b' extra\n"
                "               ^",
            ),
            (
                "os_name not 'a'",
                "Expected 'in' after 'not'\n    os_name not 'a'\n                ^",
            ),
            (
                "OS_NAME == 'a'",
                "Expected a marker variable or quoted string\n"
                "    OS_NAME == 'a'\n"
                "    ^",
            ),
        ],
    )
    def test_invalid_marker_message(self, text: str, message: str) -> None:
        with pytest.raises(InvalidMarker) as ctx:
            Marker(text)
        assert str(ctx.value) == message
        assert isinstance(ctx.value, ValueError)


class TestDefaultEnvironment:
    def test_keys_and_string_values(self) -> None:
        environment = default_environment()

        assert set(environment) == ENVIRONMENT_KEYS
        assert all(isinstance(value, str) for value in environment.values())
        assert environment["os_name"] == os.name
        assert environment["sys_platform"] == sys.platform
        assert environment["implementation_name"] == sys.implementation.name
        assert environment["python_version"] == (
            f"{sys.version_info.major}.{sys.version_info.minor}"
        )
        assert environment["python_full_version"].startswith(
            f"{sys.version_info.major}.{sys.version_info.minor}."
            f"{sys.version_info.micro}"
        )

    def test_result_is_a_copy_the_caller_may_change(self) -> None:
        first = cast("dict[str, str]", default_environment())
        untouched = dict(first)
        first["os_name"] = "changed"
        first["added"] = "value"
        del first["sys_platform"]

        assert default_environment() == untouched
        assert _cached_default_environment() == untouched
        assert default_environment() == untouched

    def test_cached_environment_is_rebuilt_after_cache_clear(self) -> None:
        before = dict(_cached_default_environment())
        assert set(before) == ENVIRONMENT_KEYS

        _cached_default_environment.cache_clear()

        assert _cached_default_environment() == before
        assert default_environment() == before
        _cached_default_environment.cache_clear()
        _cached_default_environment.cache_clear()
        assert default_environment() == before

    def test_environment_type_names_the_default_keys(self) -> None:
        assert get_type_hints(Environment) == dict.fromkeys(ENVIRONMENT_KEYS, str)
        assert Environment.__required_keys__ == frozenset(ENVIRONMENT_KEYS)
        assert Environment.__optional_keys__ == frozenset()

    def test_evaluate_context_values(self) -> None:
        assert set(get_args(EvaluateContext)) == {
            "metadata",
            "lock_file",
            "requirement",
        }


class TestPrepareEnvironment:
    @pytest.mark.parametrize(
        ("context", "added"),
        [
            ("metadata", {"extra": ""}),
            ("lock_file", {"extras": frozenset(), "dependency_groups": frozenset()}),
            ("requirement", {}),
        ],
    )
    def test_keys_added_by_context(
        self, context: EvaluateContext, added: dict[str, Any]
    ) -> None:
        prepared = prepare_environment(context=context)

        assert set(prepared) == ENVIRONMENT_KEYS | set(added)
        assert {key: prepared[key] for key in added} == added
        host = default_environment()
        for key in ENVIRONMENT_KEYS - {"python_full_version"}:
            assert prepared[key] == cast("dict[str, str]", host)[key]

    def test_default_context_is_metadata(self) -> None:
        assert prepare_environment() == prepare_environment(context="metadata")
        assert prepare_environment(None) == prepare_environment({}, "metadata")

    @pytest.mark.parametrize(
        ("given", "expected"),
        [
            ("A__b", "a-b"),
            (["X", "y"], frozenset({"x", "y"})),
            (("Fancy.Feature",), frozenset({"fancy-feature"})),
            ({"GPU", "docs"}, frozenset({"gpu", "docs"})),
            (frozenset(), ""),
            ([], ""),
            ("", ""),
        ],
    )
    @pytest.mark.parametrize("context", ["metadata", "lock_file", "requirement"])
    def test_extra_override_is_canonicalized_in_every_context(
        self, context: EvaluateContext, given: object, expected: object
    ) -> None:
        overrides = cast("dict[str, Any]", {"extra": given})

        assert prepare_environment(overrides, context)["extra"] == expected

    @pytest.mark.parametrize(
        ("key", "given", "expected"),
        [
            ("python_full_version", "3.13.0+", "3.13.0+local"),
            ("python_full_version", "3.13.0+local", "3.13.0+local"),
            ("python_full_version", "3.13.0", "3.13.0"),
            ("python_full_version", "+", "+local"),
            ("python_version", "3.13+", "3.13+"),
            ("implementation_version", "3.13.0+", "3.13.0+"),
        ],
    )
    def test_only_python_full_version_is_repaired(
        self, key: str, given: str, expected: str
    ) -> None:
        assert prepare_environment({key: given})[key] == expected

    def test_set_valued_overrides_are_not_canonicalized(self) -> None:
        prepared = prepare_environment({"extras": {"A_b"}}, "lock_file")

        assert prepared["extras"] == {"A_b"}
        assert prepared["dependency_groups"] == frozenset()
        assert prepare_environment({"extras": {"A_b"}})["extras"] == {"A_b"}

    def test_prepared_result_feeds_evaluate_prepared(self) -> None:
        prepared = prepare_environment(
            {"extra": ["Docs", "gpu"], "os_name": "magic"}, "requirement"
        )

        assert Marker('extra == "docs" and os_name == "magic"').evaluate_prepared(
            prepared
        )
        assert not Marker('extra != "gpu"').evaluate_prepared(prepared)
        prepared["extra"] = "docs"
        assert Marker('extra != "gpu"').evaluate_prepared(prepared)


class TestEvaluate:
    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("python_version ~= '3.10'", True),
            ("python_version === '3.11'", True),
            ("python_version == '3.11.*'", True),
            ("python_version == '3.*'", True),
            ("python_version == '3.11.0'", True),
            ("python_version != '3.11'", False),
            ("python_version > '3.9'", True),
            ("python_version > '3.11'", False),
            ("python_version >= '3.11'", True),
            ("python_version < '3.11'", False),
            ("python_version <= '3.11'", True),
            ("'3.9' < python_version", True),
            ("'3.12' > python_version", True),
            ("'3.12' <= python_version", False),
            ("python_version in '3.10 3.11'", True),
            ("python_version not in '3.10 3.11'", False),
            ("'3.1' in python_version", True),
            ("python_version >= 'abc'", False),
            ("python_version == 'abc'", False),
            ("'abc' <= python_version", False),
            ("python_full_version == '3.11'", False),
            ("python_full_version >= '3.11.4rc1'", True),
            ("python_full_version in '3.11.4 3.11.5'", True),
            ("implementation_version >= '3.11'", True),
            ("platform_release == '6.8.0-1019-oracle'", True),
            ("platform_release >= '6.8'", False),
            ("platform_release < '7'", False),
        ],
    )
    def test_version_valued_names(self, text: str, expected: bool) -> None:
        assert Marker(text).evaluate(FIXED_ENVIRONMENT) is expected
        assert Marker(text).evaluate_prepared(FIXED_ENVIRONMENT) is expected

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("os_name == 'posix'", True),
            ("os_name != 'nt'", True),
            ("os_name != 'posix'", False),
            ("os_name < 'q'", False),
            ("os_name > 'a'", False),
            ("os_name <= 'posix'", True),
            ("os_name >= 'posix'", True),
            ("os_name >= 'pos'", False),
            ("os_name <= 'q'", False),
            ("os_name in 'posix nt'", True),
            ("os_name not in 'posix nt'", False),
            ("'pos' in os_name", True),
            ("'nt' not in os_name", True),
            ("'' in os_name", True),
            ("platform_system == 'linux'", False),
            ("platform_system == 'Linux'", True),
        ],
    )
    def test_string_valued_names(self, text: str, expected: bool) -> None:
        assert Marker(text).evaluate(FIXED_ENVIRONMENT) is expected
        assert Marker(text).evaluate_prepared(FIXED_ENVIRONMENT) is expected

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            (
                "os_name == 'nt' or os_name == 'posix' and sys_platform == 'win32'",
                False,
            ),
            (
                "(os_name == 'nt' or os_name == 'posix') and sys_platform == 'linux'",
                True,
            ),
            (
                "os_name == 'nt' and sys_platform == 'x' or sys_platform == 'linux'",
                True,
            ),
            (
                "os_name == 'nt' and (sys_platform == 'x' or sys_platform == 'linux')",
                False,
            ),
            (
                "os_name == 'posix' and (sys_platform == 'x' or "
                "(sys_platform == 'linux' and python_version >= '3.11'))",
                True,
            ),
        ],
    )
    def test_and_binds_tighter_than_or(self, text: str, expected: bool) -> None:
        marker = Marker(text)

        assert marker.evaluate(FIXED_ENVIRONMENT) is expected
        assert Marker(str(marker)).evaluate(FIXED_ENVIRONMENT) is expected

    @pytest.mark.parametrize("text", ["os_name ~= 'posix'", "'posix' === os_name"])
    def test_operator_undefined_on_plain_strings(self, text: str) -> None:
        with pytest.raises(UndefinedComparison):
            Marker(text).evaluate(FIXED_ENVIRONMENT)
        with pytest.raises(UndefinedComparison):
            Marker(text).evaluate_prepared(FIXED_ENVIRONMENT)

    @pytest.mark.parametrize(
        ("text", "context", "name"),
        [
            ("extra == 'x'", "requirement", "extra"),
            ("extra == 'x'", "lock_file", "extra"),
            ("'x' in extras", "metadata", "extras"),
            ("'x' in extras", "requirement", "extras"),
            ("'x' not in dependency_groups", "metadata", "dependency_groups"),
        ],
    )
    def test_name_missing_from_context(
        self, text: str, context: EvaluateContext, name: str
    ) -> None:
        with pytest.raises(UndefinedEnvironmentName) as ctx:
            Marker(text).evaluate(FIXED_ENVIRONMENT, context)
        assert ctx.value.args == (name,)

    def test_default_context_is_metadata(self) -> None:
        assert Marker("extra == ''").evaluate() is True
        assert Marker("extra == ''").evaluate(None, "metadata") is True
        assert Marker("extra != ''").evaluate(FIXED_ENVIRONMENT) is False

    @pytest.mark.parametrize(
        ("variable", "op"),
        [("extras", "=="), ("dependency_groups", "!="), ("extras", "in")],
    )
    def test_set_valued_name_on_the_left_message(self, variable: str, op: str) -> None:
        marker = Marker(f"{variable} {op} 'doc'")
        message = (
            f"Set-valued marker '{variable}' can only be used with the membership "
            f'form (e.g. "<name>" in {variable}); it cannot appear on the '
            f"left-hand side of '{op}'."
        )

        with pytest.raises(UndefinedComparison) as ctx:
            marker.evaluate(context="lock_file")
        assert str(ctx.value) == message
        with pytest.raises(UndefinedComparison) as prepared_ctx:
            marker.evaluate_prepared({variable: frozenset({"doc"})})
        assert str(prepared_ctx.value) == message

    @pytest.mark.parametrize("variable", ["extras", "dependency_groups"])
    def test_set_valued_name_given_a_string_message(self, variable: str) -> None:
        marker = Marker(f"'doc' in {variable}")

        with pytest.raises(UndefinedComparison) as ctx:
            marker.evaluate({variable: "docs"}, context="lock_file")
        assert str(ctx.value) == f"Marker '{variable}' must be a set, not 'docs'."
        with pytest.raises(UndefinedComparison) as prepared_ctx:
            marker.evaluate_prepared({variable: "docs"})
        assert str(prepared_ctx.value) == str(ctx.value)

    @pytest.mark.parametrize(
        ("text", "value", "shown"),
        [
            ("extra == 'doc'", None, "None"),
            ("extra == 'doc'", 3, "3"),
            ("'doc' == extra", 3, "3"),
        ],
    )
    def test_prepared_extra_of_another_type_message(
        self, text: str, value: object, shown: str
    ) -> None:
        environment = cast("dict[str, Any]", {"extra": value})

        with pytest.raises(UndefinedComparison) as ctx:
            Marker(text).evaluate_prepared(environment)
        assert str(ctx.value) == f"Marker 'extra' must be a string, not {shown}."

    def test_membership_names_are_canonicalized_when_evaluated(self) -> None:
        marker = Marker("'X_y' in extras")

        assert marker.evaluate({"extras": {"x.Y"}}, "lock_file") is True
        assert marker.evaluate_prepared({"extras": {"x.Y"}}) is True
        assert marker.evaluate_prepared({"extras": {"xy"}}) is False
        assert marker.evaluate_prepared({"extras": frozenset()}) is False
        negated = Marker("'X_y' not in dependency_groups")
        assert negated.evaluate_prepared({"dependency_groups": {"x-y"}}) is False
        assert negated.evaluate_prepared({"dependency_groups": set()}) is True

    def test_set_of_extras_in_any_context(self) -> None:
        marker = Marker("extra == 'b-c'")
        environment = cast("dict[str, Any]", {"extra": {"B_c", "other"}})

        assert marker.evaluate(environment) is True
        assert marker.evaluate(environment, "lock_file") is True
        assert marker.evaluate(environment, "requirement") is True
        assert Marker("extra != 'b-c'").evaluate(environment) is False
        assert Marker("extra != 'missing'").evaluate(environment) is True

    def test_python_full_version_repair_only_in_evaluate(self) -> None:
        untagged = {"python_full_version": "3.11.1+"}

        assert Marker("python_full_version == '3.11.1+local'").evaluate(untagged)
        assert Marker("python_full_version == '3.11.1'").evaluate(untagged)
        exact = Marker("python_full_version == '3.11.1'")
        assert exact.evaluate_prepared(untagged) is False
        assert untagged == {"python_full_version": "3.11.1+"}

    def test_evaluate_leaves_the_given_environment_alone(self) -> None:
        environment = {"os_name": "magic", "extra": "Fancy.Feature"}
        marker = Marker("os_name == 'magic' and extra == 'fancy-feature'")

        assert marker.evaluate(environment) is True
        assert marker.evaluate(environment) is True
        assert environment == {"os_name": "magic", "extra": "Fancy.Feature"}
        assert marker.evaluate_prepared(environment) is False


class TestText:
    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ('os_name == "it\'s"', 'os_name == "it\'s"'),
            ("os_name == 'say \"hi\"'", "os_name == 'say \"hi\"'"),
            ("os_name == ''", 'os_name == ""'),
            (
                "'a' ~= platform.machine and sys.platform not in 'x'",
                '"a" ~= platform_machine and sys_platform not in "x"',
            ),
            (
                "os_name == 'a'\tand\tos_name == 'b'",
                'os_name == "a" and os_name == "b"',
            ),
            ("'A_B' != extra", '"a-b" != extra'),
            ("extra in 'A_B'", 'extra in "a-b"'),
            ("extras == 'A_B'", 'extras == "A_B"'),
            ("'A_B' == extras", '"a-b" == extras'),
            ("os_name == 'A_B'", 'os_name == "A_B"'),
            (
                "os_name=='a' and (os_name=='b' and os_name=='c')",
                'os_name == "a" and (os_name == "b" and os_name == "c")',
            ),
            (
                "(os_name=='a' or os_name=='b') or os_name=='c'",
                '(os_name == "a" or os_name == "b") or os_name == "c"',
            ),
            (
                "os_name=='a' and (os_name=='b' and (os_name=='c' or os_name=='d'))",
                'os_name == "a" and (os_name == "b" and '
                '(os_name == "c" or os_name == "d"))',
            ),
            ("(((os_name=='a')))", 'os_name == "a"'),
        ],
    )
    def test_str_repr_and_state(self, text: str, expected: str) -> None:
        marker = Marker(text)

        assert str(marker) == expected
        assert str(marker) == expected
        assert repr(marker) == f"<Marker({expected!r})>"
        assert marker.__getstate__() == expected
        assert hash(marker) == hash(expected)
        assert str(Marker(expected)) == expected

    def test_equality_follows_the_normalized_text(self) -> None:
        marker = Marker("os_name=='a'")

        assert marker == Marker('(os_name == "a")')
        assert (marker != Marker('(os_name == "a")')) is False
        assert marker != Marker("os_name == 'A'")
        assert Marker("extra == 'A_b'") == Marker('extra == "a-b"')
        assert (marker == 'os_name == "a"') is False
        assert (marker != 'os_name == "a"') is True
        assert (marker == None) is False  # noqa: E711
        equal = {marker, Marker('os_name == "a"'), Marker("(os_name == 'a')")}
        assert len(equal) == 1
        assert {marker: "kept"}[Marker("( os_name == 'a' )")] == "kept"

    def test_copies_compare_equal(self) -> None:
        marker = Marker("extra == 'A_b' or (os_name == 'a' and os_name == 'b')")
        expected = 'extra == "a-b" or (os_name == "a" and os_name == "b")'

        for duplicate in (copy.copy(marker), copy.deepcopy(marker)):
            assert isinstance(duplicate, Marker)
            assert str(duplicate) == expected
            assert duplicate == marker
            assert hash(duplicate) == hash(marker)
            assert duplicate.evaluate({"extra": "a_B"}) is True


class TestCombination:
    @pytest.mark.parametrize(
        ("left", "op", "right", "expected"),
        [
            (
                "os_name=='a'",
                "and",
                "os_name=='b' or os_name=='c'",
                'os_name == "a" and (os_name == "b" or os_name == "c")',
            ),
            (
                "os_name=='a'",
                "or",
                "os_name=='b' and os_name=='c'",
                'os_name == "a" or (os_name == "b" and os_name == "c")',
            ),
            (
                "os_name=='a' or os_name=='b'",
                "and",
                "os_name=='c' or os_name=='d'",
                '(os_name == "a" or os_name == "b") and '
                '(os_name == "c" or os_name == "d")',
            ),
            (
                "os_name=='a' and os_name=='b'",
                "or",
                "os_name=='c' and os_name=='d'",
                '(os_name == "a" and os_name == "b") or '
                '(os_name == "c" and os_name == "d")',
            ),
            (
                "((os_name=='a'))",
                "and",
                "(((os_name=='b' or os_name == 'c')))",
                'os_name == "a" and (os_name == "b" or os_name == "c")',
            ),
            (
                "os_name=='a'",
                "and",
                "os_name=='a'",
                'os_name == "a" and os_name == "a"',
            ),
            (
                "extra == 'A_b'",
                "or",
                "'C.d' in extras",
                'extra == "a-b" or "c-d" in extras',
            ),
        ],
    )
    def test_text_of_a_combination(
        self, left: str, op: str, right: str, expected: str
    ) -> None:
        first, second = Marker(left), Marker(right)
        first_text, second_text = str(first), str(second)

        combined = first & second if op == "and" else first | second

        assert isinstance(combined, Marker)
        assert str(combined) == expected
        assert repr(combined) == f"<Marker({expected!r})>"
        assert combined == Marker(expected)
        assert hash(combined) == hash(Marker(expected))
        assert combined.__getstate__() == expected
        assert str(first) == first_text
        assert str(second) == second_text

    def test_combination_evaluates_both_sides(self) -> None:
        posix = Marker("os_name == 'posix'")
        linux = Marker("sys_platform == 'linux'")
        windows = Marker("sys_platform == 'win32'")

        assert (posix & linux).evaluate(FIXED_ENVIRONMENT) is True
        assert (posix & windows).evaluate(FIXED_ENVIRONMENT) is False
        assert (windows | posix).evaluate(FIXED_ENVIRONMENT) is True
        assert (windows | windows).evaluate(FIXED_ENVIRONMENT) is False
        assert ((windows | posix) & linux).evaluate(FIXED_ENVIRONMENT) is True
        assert (windows | (posix & windows)).evaluate_prepared(
            FIXED_ENVIRONMENT
        ) is False
        assert (windows & posix | linux).evaluate_prepared(FIXED_ENVIRONMENT) is True

    def test_combining_with_another_type_is_a_type_error(self) -> None:
        marker = Marker("os_name == 'posix'")

        with pytest.raises(TypeError):
            marker | cast("Any", 3)
        with pytest.raises(TypeError):
            marker & cast("Any", "os_name == 'posix'")
        with pytest.raises(TypeError):
            cast("Any", None) | marker
        assert str(marker) == 'os_name == "posix"'


class TestState:
    @pytest.mark.parametrize(
        ("state", "shown"),
        [
            (12345, "12345"),
            (None, "None"),
            ("nope", "'nope'"),
            ("", "''"),
            (b"os_name == 'b'", "b\"os_name == 'b'\""),
            ((1, 2, 3), "(1, 2, 3)"),
            ((None, {"other": 1}), "(None, {'other': 1})"),
            ({"other": 1}, "{'other': 1}"),
        ],
    )
    def test_rejected_state_message_and_kept_marker(
        self, state: object, shown: str
    ) -> None:
        marker = Marker("os_name == 'a'")

        with pytest.raises(
            TypeError, match=f"^{re.escape('Cannot restore Marker from ' + shown)}$"
        ):
            marker.__setstate__(state)

        assert str(marker) == 'os_name == "a"'
        assert marker == Marker('os_name == "a"')
        assert marker.evaluate({"os_name": "a"}) is True

    def test_restoring_a_string_replaces_and_normalizes(self) -> None:
        marker = Marker("os_name == 'a'")
        assert repr(marker) == "<Marker('os_name == \"a\"')>"

        marker.__setstate__("( extra == 'A_b' )")

        assert str(marker) == 'extra == "a-b"'
        assert marker.__getstate__() == 'extra == "a-b"'
        assert repr(marker) == "<Marker('extra == \"a-b\"')>"
        assert hash(marker) == hash('extra == "a-b"')
        assert marker.evaluate({"extra": "A.B"}) is True

        marker.__setstate__(marker.__getstate__())
        assert str(marker) == 'extra == "a-b"'

        with pytest.raises(TypeError, match="^Cannot restore Marker from 'os_name'$"):
            marker.__setstate__("os_name")
        assert str(marker) == 'extra == "a-b"'

        marker.__setstate__("os_name == 'b' or os_name == 'c'")
        assert str(marker) == 'os_name == "b" or os_name == "c"'
        assert marker.evaluate({"os_name": "c"}) is True

    def test_state_of_one_marker_restores_another(self) -> None:
        source = Marker(
            "python_version >= '3.8' and (os_name == 'a' or extra == 'X_y')"
        )
        target = Marker("os_name == 'b'")
        assert str(target) == 'os_name == "b"'

        target.__setstate__(source.__getstate__())

        assert target == source
        assert hash(target) == hash(source)
        assert str(target) == (
            'python_version >= "3.8" and (os_name == "a" or extra == "x-y")'
        )
        assert str(source) == str(target)
