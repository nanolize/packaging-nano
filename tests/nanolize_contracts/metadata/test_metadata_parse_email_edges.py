"""Edges of packaging.metadata.parse_email: what goes to raw, what to unparsed."""

from __future__ import annotations

import pytest

from packaging.metadata import parse_email


@pytest.mark.parametrize("data", ["", b""])
def test_empty_input_gives_two_empty_dicts(data: str | bytes) -> None:
    result = parse_email(data)

    assert isinstance(result, tuple)
    raw, unparsed = result
    assert isinstance(raw, dict)
    assert isinstance(unparsed, dict)
    assert raw == {}
    assert unparsed == {}


def test_single_empty_import_name_is_an_empty_list() -> None:
    raw, unparsed = parse_email("Import-Name:\n")

    assert raw == {"import_names": []}
    assert unparsed == {}


def test_empty_import_name_given_twice_keeps_both_values() -> None:
    raw, unparsed = parse_email("Import-Name:\nImport-Name:\n")

    assert raw == {"import_names": ["", ""]}
    assert unparsed == {}


def test_empty_import_namespace_keeps_the_empty_string() -> None:
    # Only Import-Name has the "empty header means empty list" special case.
    raw, unparsed = parse_email("Import-Namespace:\n")

    assert raw == {"import_namespaces": [""]}
    assert unparsed == {}


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("Keywords:", [""]),
        ("Keywords: a,,b,", ["a", "", "b", ""]),
        ("Keywords:  one two ,three", ["one two", "three"]),
    ],
)
def test_keywords_split_on_commas_and_stripped(
    given: str, expected: list[str]
) -> None:
    raw, unparsed = parse_email(given)

    assert raw == {"keywords": expected}
    assert unparsed == {}


def test_keywords_given_twice_are_unparsed() -> None:
    raw, unparsed = parse_email("Keywords: a, b\nKeywords: c")

    assert raw == {}
    assert unparsed == {"keywords": ["a, b", "c"]}


def test_header_names_are_matched_case_insensitively_when_repeated() -> None:
    raw, unparsed = parse_email("Name: a\nNAME: b\nVersion: 1")

    assert raw == {"version": "1"}
    assert unparsed == {"name": ["a", "b"]}


def test_unknown_header_repeated_is_one_lowercased_unparsed_list() -> None:
    raw, unparsed = parse_email("X-Foo: 1\nName: pkg\nx-foo: 2")

    assert raw == {"name": "pkg"}
    assert unparsed == {"x-foo": ["1", "2"]}


def test_body_becomes_description_beside_headers() -> None:
    raw, unparsed = parse_email("Name: a\nVersion: 1\n\nbody\nline2\n")

    assert raw == {"name": "a", "version": "1", "description": "body\nline2\n"}
    assert unparsed == {}


def test_headers_without_body_have_no_description() -> None:
    raw, unparsed = parse_email("Name: a\n\n")

    assert raw == {"name": "a"}
    assert unparsed == {}


def test_bytes_body_is_decoded_as_utf8() -> None:
    raw, unparsed = parse_email("Name: a\n\nhéllo \U0001f44b\n".encode())

    assert raw == {"name": "a", "description": "héllo \U0001f44b\n"}
    assert unparsed == {}


def test_bytes_headers_are_decoded_as_utf8() -> None:
    raw, unparsed = parse_email("Summary: café\nName: x".encode())

    assert raw == {"summary": "café", "name": "x"}
    assert unparsed == {}


def test_non_utf8_bytes_in_a_known_header_move_only_that_header() -> None:
    data = "Author: café\nName: x".encode("latin1")

    raw, unparsed = parse_email(data)

    assert raw == {"name": "x"}
    assert unparsed == {"author": ["café"]}


def test_non_utf8_body_beside_description_header() -> None:
    raw, unparsed = parse_email(b"Description: x\n\n\xc0")

    assert raw == {"description": "x"}
    assert list(unparsed) == ["description"]
    undecoded: list[object] = list(unparsed["description"])
    assert undecoded == [b"\xc0"]


def test_description_header_and_body_are_both_unparsed_beside_other_fields() -> None:
    raw, unparsed = parse_email("Name: a\nDescription: one\n\ntwo\n")

    assert raw == {"name": "a"}
    assert unparsed == {"description": ["one", "two\n"]}


def test_folded_header_value_keeps_its_continuation_lines() -> None:
    raw, unparsed = parse_email("License: a\n  b\n\tc\nName: x")

    assert raw == {"license": "a\n  b\n\tc", "name": "x"}
    assert unparsed == {}


def test_project_urls_with_distinct_labels_and_a_missing_url() -> None:
    raw, unparsed = parse_email(
        "Project-URL: a, 1\nProject-URL: b , 2,3\nProject-URL: c"
    )

    assert raw == {"project_urls": {"a": "1", "b": "2,3", "c": ""}}
    assert unparsed == {}


def test_list_field_values_keep_their_order_and_case() -> None:
    raw, unparsed = parse_email(
        "Dynamic: Zeta\nClassifier: B :: b\nDynamic: alpha\nClassifier: A :: a"
    )

    assert raw == {
        "dynamic": ["Zeta", "alpha"],
        "classifiers": ["B :: b", "A :: a"],
    }
    assert unparsed == {}


def test_str_and_bytes_of_the_same_text_parse_alike() -> None:
    text = (
        "Metadata-Version: 2.6\n"
        "Name: pkg\n"
        "Version: 1.0\n"
        "Keywords: a, b\n"
        "Project-URL: home, https://example.com\n"
        "Bogus: yes\n"
        "\n"
        "Body\n"
    )
    expected_raw = {
        "metadata_version": "2.6",
        "name": "pkg",
        "version": "1.0",
        "keywords": ["a", "b"],
        "project_urls": {"home": "https://example.com"},
        "description": "Body\n",
    }

    assert parse_email(text) == (expected_raw, {"bogus": ["yes"]})
    assert parse_email(text.encode()) == (expected_raw, {"bogus": ["yes"]})


def test_each_call_returns_fresh_results() -> None:
    text = "Name: pkg\nClassifier: A\nBogus: yes\n"

    first_raw, first_unparsed = parse_email(text)
    first_raw["classifiers"].append("changed")
    first_raw["name"] = "other"
    first_unparsed["bogus"].append("changed")
    second_raw, second_unparsed = parse_email(text)

    assert second_raw == {"name": "pkg", "classifiers": ["A"]}
    assert second_unparsed == {"bogus": ["yes"]}
