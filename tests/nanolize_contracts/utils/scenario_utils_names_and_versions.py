"""Scenarios for name and version canonicalization in ``packaging.utils``."""

from __future__ import annotations

from packaging.utils import (
    NormalizedName,
    canonicalize_name,
    canonicalize_version,
    is_normalized_name,
)
from packaging.version import Version


def scenario_name_mixed_case_with_every_separator() -> str:
    return canonicalize_name("My.Package_Name-X")


def scenario_name_long_runs_of_mixed_separators() -> str:
    return canonicalize_name("a-_-.._--b__..c")


def scenario_name_only_separators() -> str:
    return canonicalize_name("_._")


def scenario_name_separators_at_both_ends() -> str:
    return canonicalize_name("..Name__")


def scenario_name_digits_only() -> str:
    return canonicalize_name("2048")


def scenario_name_with_tab_and_space() -> str:
    return canonicalize_name("A\tB c")


def scenario_name_non_ascii_upper_case() -> str:
    return canonicalize_name("\u00c9t\u00c9_X")


def scenario_name_validate_single_upper_case_letter() -> str:
    return canonicalize_name("Q", validate=True)


def scenario_name_validate_two_characters() -> str:
    return canonicalize_name("A9", validate=True)


def scenario_name_validate_inner_separator_run() -> str:
    return canonicalize_name("a._-._-b", validate=True)


def scenario_name_validate_empty() -> str:
    return canonicalize_name("", validate=True)


def scenario_name_validate_single_dot() -> str:
    return canonicalize_name(".", validate=True)


def scenario_name_validate_trailing_underscore() -> str:
    return canonicalize_name("name_", validate=True)


def scenario_name_validate_leading_dot() -> str:
    return canonicalize_name(".name", validate=True)


def scenario_name_validate_trailing_newline() -> str:
    return canonicalize_name("name\n", validate=True)


def scenario_name_validate_inner_space() -> str:
    return canonicalize_name("my name", validate=True)


def scenario_name_validate_non_ascii_letter() -> str:
    return canonicalize_name("caf\u00e9", validate=True)


def scenario_name_validate_extras_bracket() -> str:
    return canonicalize_name("pkg[extra]", validate=True)


def scenario_name_validate_false_given_explicitly() -> str:
    return canonicalize_name("_Odd_", validate=False)


def scenario_name_canonicalized_three_times() -> list[str]:
    first = canonicalize_name("Zope..Interface__X")
    second = canonicalize_name(first)
    third = canonicalize_name(second, validate=True)
    return [first, second, third]


def scenario_name_valid_after_rejected_call() -> list[str]:
    results = []
    try:
        canonicalize_name("-x", validate=True)
    except ValueError as exc:
        results.append(type(exc).__name__ + ": " + str(exc))
    results.append(canonicalize_name("-x"))
    results.append(canonicalize_name("x", validate=True))
    return results


def scenario_normalized_name_given_unnormalized_text() -> list[str]:
    wrapped = NormalizedName("Not_Normal")
    return [wrapped, canonicalize_name(wrapped)]


def scenario_is_normalized_many_names() -> dict[str, bool]:
    names = [
        "",
        "a",
        "A",
        "0",
        "a0",
        "a-0",
        "0-0",
        "a-b-c-d",
        "a--b",
        "a.b",
        "a_b",
        "-a",
        "a-",
        "-",
        "a b",
        "a\n",
        "\u00e9",
        "\u0663",
        "abc-def-",
        "pkg[extra]",
    ]
    return {name: is_normalized_name(name) for name in names}


def scenario_is_normalized_before_and_after_canonicalize() -> list[bool]:
    name = "Oslo.Concurrency"
    return [is_normalized_name(name), is_normalized_name(canonicalize_name(name))]


def scenario_version_single_zero_release() -> str:
    return canonicalize_version("0")


def scenario_version_many_zero_segments_with_epoch() -> str:
    return canonicalize_version("5!0.0.0.0")


def scenario_version_zero_between_nonzero_segments() -> str:
    return canonicalize_version("3.0.4.0.0")


def scenario_version_trailing_zero_before_pre_post_dev_local() -> str:
    return canonicalize_version("1.2.0.0b3.post4.dev5+abc.6")


def scenario_version_alternate_spellings() -> list[str]:
    spellings = [
        "V2.0.0",
        "2.0.0-beta.1",
        "2.0.0_preview2",
        "2.0.0.rev3",
        "2.0.0-7",
        "2.0.0.POST",
        "2.0.0dev",
        "\t2.0.0\n",
    ]
    return [canonicalize_version(spelling) for spelling in spellings]


def scenario_version_alternate_spellings_keeping_zeros() -> list[str]:
    spellings = ["V2.0.0", "2.0.0-beta.1", "2.0.0_preview2", "2.0.0.rev3", "2.0.0-7"]
    return [
        canonicalize_version(spelling, strip_trailing_zero=False)
        for spelling in spellings
    ]


def scenario_version_local_segment_with_zeros() -> list[str]:
    return [
        canonicalize_version("1.0+0.0"),
        canonicalize_version("1.0+ABC-0_1"),
        canonicalize_version("1.0+0.0", strip_trailing_zero=False),
    ]


def scenario_version_large_numbers() -> str:
    return canonicalize_version("2026.12.02.0000000000")


def scenario_version_invalid_strings() -> list[str]:
    invalid = ["", " ", "1.0.", ".1", "1.0+", "1.0!2", "a.b.c", "1,0", "1.0\u0663"]
    return [canonicalize_version(text) for text in invalid]


def scenario_version_invalid_string_keeping_zeros() -> str:
    return canonicalize_version("1.0.0-final-0", strip_trailing_zero=False)


def scenario_version_object_with_trailing_zeros() -> list[str]:
    version = Version("4!3.0.0rc0")
    return [
        canonicalize_version(version),
        str(version),
        canonicalize_version(version, strip_trailing_zero=False),
        canonicalize_version(version),
    ]


def scenario_version_object_without_trailing_zeros() -> list[str]:
    version = Version("3.1.4")
    return [
        canonicalize_version(version),
        canonicalize_version(version, strip_trailing_zero=False),
    ]


def scenario_version_canonical_form_fed_back() -> list[str]:
    first = canonicalize_version("1.0.0.post0")
    second = canonicalize_version(first)
    third = canonicalize_version(second, strip_trailing_zero=False)
    return [first, second, third]
