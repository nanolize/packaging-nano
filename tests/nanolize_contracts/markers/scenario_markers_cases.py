# ruff: noqa: INP001
"""Inputs to ``packaging.markers`` whose results are recorded on the original."""

from __future__ import annotations

from collections.abc import Set as AbstractSet
from typing import Any, cast

from packaging.markers import Marker, prepare_environment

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


def scenario_parse_empty_string() -> str:
    return str(Marker(""))


def scenario_parse_whitespace_only() -> str:
    return str(Marker(" \t "))


def scenario_parse_missing_right_operand() -> str:
    return str(Marker("os_name =="))


def scenario_parse_single_equals_sign() -> str:
    return str(Marker("os_name = 'a'"))


def scenario_parse_empty_parentheses() -> str:
    return str(Marker("()"))


def scenario_parse_uppercase_and() -> str:
    return str(Marker("os_name == 'a' AND os_name == 'b'"))


def scenario_parse_mismatched_quotes() -> str:
    return str(Marker("os_name == \"a'"))


def scenario_parse_leading_not() -> str:
    return str(Marker("not os_name == 'a'"))


def scenario_parse_trailing_semicolon() -> str:
    return str(Marker("os_name == 'a' ;"))


def scenario_parse_doubled_or() -> str:
    return str(Marker("os_name == 'a' or or os_name == 'b'"))


def scenario_parse_newline_between_atoms() -> str:
    return str(Marker("os_name == 'a' and\nos_name == 'b'"))


def scenario_parse_unclosed_parenthesis() -> str:
    return str(Marker("(os_name == 'a' or os_name == 'b'"))


def scenario_parse_unknown_variable() -> str:
    return str(Marker("os_nam == 'a'"))


def scenario_parse_unquoted_value() -> str:
    return str(Marker("python_version >= 3.8"))


def scenario_repr_of_deeply_nested_groups() -> str:
    return repr(
        Marker(
            "((os_name == 'a' or (os_name == 'b' and (os_name == 'c' or "
            "os_name == 'd'))) and python_version < '4') or extra == 'E_f'"
        )
    )


def scenario_str_of_all_operators_with_spacing_removed() -> list[str]:
    operators = ["<=", "<", "!=", "==", ">=", ">", "~=", "==="]
    return [str(Marker(f"python_version{op}'3.8'")) for op in operators]


def scenario_str_of_legacy_variable_names() -> list[str]:
    names = [
        "os.name",
        "sys.platform",
        "platform.version",
        "platform.machine",
        "platform.python_implementation",
        "python_implementation",
    ]
    return [str(Marker(f"{name} == 'x'")) for name in names]


def scenario_str_of_value_with_backslash_escape() -> str:
    return str(Marker(r"os_name == 'a\\b'"))


def scenario_evaluate_variable_against_variable() -> list[bool]:
    return [
        Marker("os_name == sys_platform").evaluate(FIXED_ENVIRONMENT),
        Marker("os_name == os_name").evaluate(FIXED_ENVIRONMENT),
        Marker("extra == os_name").evaluate(FIXED_ENVIRONMENT),
    ]


def scenario_evaluate_two_quoted_strings() -> bool:
    return Marker("'a' == 'a'").evaluate(FIXED_ENVIRONMENT)


def scenario_evaluate_compatible_release_on_os_name() -> bool:
    return Marker("os_name ~= 'posix'").evaluate(FIXED_ENVIRONMENT)


def scenario_evaluate_arbitrary_equality_on_sys_platform() -> bool:
    return Marker("'linux' === sys_platform").evaluate(FIXED_ENVIRONMENT)


def scenario_evaluate_less_than_on_a_set_of_extras() -> bool:
    return Marker("extra < 'doc'").evaluate({"extra": {"doc"}})


def scenario_evaluate_membership_in_a_set_of_extras() -> bool:
    return Marker("'doc' in extra").evaluate({"extra": frozenset({"doc"})})


def scenario_evaluate_extra_operators_on_empty_extra() -> list[bool]:
    texts = [
        "extra == ''",
        "extra != 'a'",
        "extra in 'abc'",
        "'a' in extra",
        "extra < 'a'",
        "extra <= ''",
        "extra >= 'a'",
    ]
    return [Marker(text).evaluate(FIXED_ENVIRONMENT) for text in texts]


def scenario_evaluate_compatible_release_on_empty_extra() -> bool:
    return Marker("extra ~= 'a'").evaluate(FIXED_ENVIRONMENT)


def scenario_evaluate_os_name_given_as_a_set() -> bool:
    return Marker("os_name == 'x'").evaluate({"os_name": {"x"}})


def scenario_evaluate_membership_in_os_name_given_as_a_set() -> list[bool]:
    environment = {"os_name": {"x"}}
    return [
        Marker("'x' in os_name").evaluate(environment),
        Marker("'x' == os_name").evaluate(environment),
        Marker("'x' not in os_name").evaluate(environment),
    ]


def scenario_evaluate_unknown_context() -> bool:
    return Marker("extra == 'x'").evaluate(FIXED_ENVIRONMENT, cast("Any", "bogus"))


def scenario_evaluate_extras_given_as_a_list_in_lock_file() -> list[bool]:
    environment = cast("dict[str, Any]", {"extras": ["Docs", "gpu"]})
    return [
        Marker("'docs' in extras").evaluate(environment, "lock_file"),
        Marker("'cpu' in extras").evaluate(environment, "lock_file"),
        Marker("'cpu' not in extras").evaluate(environment, "lock_file"),
    ]


def scenario_evaluate_prepared_empty_environment() -> bool:
    return Marker("'3.8' <= python_version").evaluate_prepared({})


def scenario_evaluate_prepared_second_atom_missing() -> bool:
    marker = Marker("os_name == 'posix' or sys_platform == 'linux'")
    return marker.evaluate_prepared({"os_name": "posix"})


def scenario_evaluate_prepared_extra_given_as_a_list() -> bool:
    environment = cast("dict[str, Any]", {"extra": ["doc"]})
    return Marker("extra == 'doc'").evaluate_prepared(environment)


def scenario_evaluate_prepared_empty_set_of_extras() -> list[bool]:
    environment: dict[str, frozenset[str]] = {"extra": frozenset()}
    return [
        Marker("extra == ''").evaluate_prepared(environment),
        Marker("extra != 'doc'").evaluate_prepared(environment),
        Marker("'doc' == extra").evaluate_prepared(environment),
    ]


def scenario_evaluate_version_wildcards_and_prereleases() -> list[bool]:
    texts = [
        "python_full_version == '3.11.*'",
        "python_full_version != '3.11.*'",
        "python_full_version ~= '3.11.0'",
        "python_full_version < '3.11.4rc1'",
        "python_full_version === '3.11.4'",
        "python_full_version > '3.11.4.dev1'",
        "python_version == '3.11+local'",
        "'3.11.4' in python_full_version",
        "python_full_version in '3.11'",
    ]
    return [Marker(text).evaluate(FIXED_ENVIRONMENT) for text in texts]


def scenario_prepare_environment_extra_names_as_a_list() -> list[Any]:
    prepared = prepare_environment({"extra": cast("Any", ["Z_z", "a.A", "z-z"])})
    extra = prepared["extra"]
    return [isinstance(extra, str), isinstance(extra, AbstractSet), *sorted(extra)]


def scenario_prepare_environment_override_values() -> dict[str, Any]:
    overrides = cast("dict[str, Any]", dict(FIXED_ENVIRONMENT))
    overrides.update({"extra": "Fancy__Feature", "python_full_version": "3.13.0a1+"})
    prepared = prepare_environment(overrides, "lock_file")
    shown: dict[str, Any] = {}
    for key in sorted(prepared):
        value = prepared[key]
        shown[key] = value if isinstance(value, str) else sorted(value)
    return shown


def scenario_setstate_empty_tuple() -> str:
    marker = Marker("os_name == 'a'")
    marker.__setstate__(())
    return str(marker)


def scenario_setstate_pair_without_a_dict() -> str:
    marker = Marker("os_name == 'a'")
    marker.__setstate__((None, "os_name == 'b'"))
    return str(marker)


def scenario_setstate_string_with_trailing_newline() -> str:
    marker = Marker("os_name == 'a'")
    marker.__setstate__("os_name == 'b'\n")
    return str(marker)


def scenario_setstate_string_twice() -> list[str]:
    marker = Marker("os_name == 'a'")
    seen = [str(marker), repr(marker)]
    marker.__setstate__("'B_c' in extras")
    seen += [str(marker), repr(marker)]
    marker.__setstate__("sys_platform == 'x' or (os_name == 'y')")
    seen += [str(marker), repr(marker), marker.__getstate__()]
    return seen


def scenario_combination_chain_of_mixed_operators() -> list[str]:
    a, b, c = (Marker(f"os_name == '{name}'") for name in "abc")
    return [
        str(a & b | c),
        str(a | b & c),
        str((a | b) & c),
        str(a & (b | c)),
        str((a | b) | (b | c)),
        str((a & b) & (b | c) & a),
        str((a | b) & (a | b)),
        str(a | (b & c) | a),
    ]


def scenario_equality_and_hash_across_spellings() -> list[bool]:
    spaced = Marker("  ( os_name=='a' )  ")
    plain = Marker('os_name == "a"')
    other = Marker('os_name == "a" and os_name == "a"')
    return [
        spaced == plain,
        hash(spaced) == hash(plain),
        spaced != other,
        plain == (plain & plain),
        (plain & plain) == other,
        spaced.__eq__(cast("Any", "os_name == 'a'")) is NotImplemented,
    ]
