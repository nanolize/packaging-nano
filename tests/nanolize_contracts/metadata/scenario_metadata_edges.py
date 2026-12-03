"""Inputs at the edges of packaging.metadata, one per function."""

from __future__ import annotations

from packaging.metadata import (
    ExceptionGroup,
    InvalidMetadata,
    Metadata,
    RawMetadata,
    RFC822Message,
    RFC822Policy,
    parse_email,
)


def parsed(data: bytes | str) -> list[list[tuple[str, str]]]:
    """Both dicts of parse_email as sorted (key, repr of value) pairs."""
    raw, unparsed = parse_email(data)
    return [
        sorted((key, repr(value)) for key, value in raw.items()),
        sorted((key, repr(value)) for key, value in unparsed.items()),
    ]


def problems(group: ExceptionGroup[Exception]) -> list[tuple[str, str]]:
    found = []
    for exc in group.exceptions:
        field = exc.field if isinstance(exc, InvalidMetadata) else "?"
        found.append((field, str(exc)))
    return sorted(found)


def from_raw_problems(raw: RawMetadata) -> list[tuple[str, str]]:
    try:
        Metadata.from_raw(raw)
    except ExceptionGroup as group:
        return [("message", group.message), *problems(group)]
    return []


def from_email_problems(data: bytes | str) -> list[tuple[str, str]]:
    try:
        Metadata.from_email(data)
    except ExceptionGroup as group:
        return [("message", group.message), *problems(group)]
    return []


def scenario_parse_email_value_with_spaces_around() -> object:
    return parsed("Name:    spaced   \nSummary:\ttabbed\t")


def scenario_parse_email_first_line_is_no_header() -> object:
    return parsed("Name: a\nnot a header\nVersion: 1")


def scenario_parse_email_crlf_line_endings() -> object:
    return parsed("Name: a\r\nVersion: 1\r\n\r\nbody\r\n")


def scenario_parse_email_only_blank_lines() -> object:
    return parsed("\n\n\n")


def scenario_parse_email_encoded_word_in_header() -> object:
    return parsed(b"Author: =?utf-8?q?caf=C3=A9?=")


def scenario_parse_email_header_with_empty_value() -> object:
    return parsed("Name:\nClassifier:\nKeywords:\nProject-URL:\nX-Other:")


def scenario_parse_email_multipart_body_keys_only() -> object:
    raw, unparsed = parse_email(
        "Name: example\n"
        'Content-Type: multipart/mixed; boundary="B"\n'
        "\n"
        "--B\n"
        "Content-Type: text/plain\n"
        "\n"
        "text\n"
        "--B--\n"
    )
    return [sorted(raw), sorted(unparsed), len(unparsed["description"])]


def scenario_parse_email_same_project_url_label_in_other_case() -> object:
    return parsed("Project-URL: Home, a\nProject-URL: home, b")


def scenario_parse_email_bytes_mixing_utf8_and_latin1_headers() -> object:
    return parsed("Author: café\n".encode() + "Maintainer: café\n".encode("latin1"))


def scenario_from_raw_every_newer_field_under_version_1_0() -> object:
    return from_raw_problems(
        {
            "metadata_version": "1.0",
            "name": "pkg",
            "version": "1.0",
            "supported_platforms": ["x"],
            "download_url": "u",
            "classifiers": ["c"],
            "requires": ["r"],
            "provides": ["p"],
            "obsoletes": ["o"],
            "maintainer": "m",
            "maintainer_email": "m@example.com",
            "requires_dist": ["d"],
            "provides_dist": ["d"],
            "obsoletes_dist": ["d"],
            "requires_python": ">=3",
            "requires_external": ["e"],
            "project_urls": {"a": "b"},
            "description_content_type": "text/plain",
            "provides_extra": ["x"],
            "dynamic": ["summary"],
            "license_expression": "MIT",
            "license_files": ["LICENSE"],
            "import_names": ["pkg"],
            "import_namespaces": ["ns"],
        }
    )


def scenario_from_raw_several_invalid_values_at_once() -> object:
    return from_raw_problems(
        {
            "metadata_version": "2.6",
            "name": "pkg name",
            "version": "one",
            "summary": "two\nlines",
            "requires_python": "three",
            "requires_dist": ["ok", "not ok!"],
            "provides_extra": ["fine", "_bad_"],
            "license_expression": "not a license",
            "license_files": ["a/../b"],
            "dynamic": ["Version"],
            "import_names": ["1abc"],
            "import_namespaces": ["a.b;public"],
        }
    )


def scenario_from_raw_metadata_version_with_spaces() -> object:
    return from_raw_problems(
        {"metadata_version": " 2.6 ", "name": "pkg", "version": "1.0"}
    )


def scenario_from_raw_version_and_specifier_with_spaces() -> object:
    meta = Metadata.from_raw(
        {
            "metadata_version": "2.6",
            "name": "pkg",
            "version": " 1.0 ",
            "requires_python": " >= 3.8 , < 4 ",
        }
    )
    return [str(meta.version), str(meta.requires_python)]


def scenario_license_files_with_dot_segment() -> object:
    return Metadata.from_raw({"license_files": ["a/./b"]}, validate=False).license_files


def scenario_license_files_with_trailing_slash() -> object:
    return Metadata.from_raw({"license_files": ["a/"]}, validate=False).license_files


def scenario_license_files_with_empty_path() -> object:
    return Metadata.from_raw({"license_files": [""]}, validate=False).license_files


def scenario_license_files_with_windows_drive_path() -> object:
    return Metadata.from_raw(
        {"license_files": ["C:\\licenses\\MIT"]}, validate=False
    ).license_files


def scenario_import_names_with_empty_name() -> object:
    return Metadata.from_raw({"import_names": [""]}, validate=False).import_names


def scenario_import_names_with_leading_space() -> object:
    return Metadata.from_raw({"import_names": [" a"]}, validate=False).import_names


def scenario_import_names_with_soft_keyword_and_unicode() -> object:
    return Metadata.from_raw(
        {"import_names": ["match", "café.type", "a  ;  private"]}, validate=False
    ).import_names


def scenario_summary_with_form_feed() -> object:
    return Metadata.from_raw({"summary": "a\fb"}, validate=False).summary


def scenario_dynamic_with_upper_case_required_field() -> object:
    return Metadata.from_raw({"dynamic": ["VERSION"]}, validate=False).dynamic


def scenario_content_type_with_upper_case_charset_parameter() -> object:
    return Metadata.from_raw(
        {"description_content_type": "Text/Markdown; CHARSET=utf-8; variant=GFM"},
        validate=False,
    ).description_content_type


def scenario_content_type_charset_latin1() -> object:
    return Metadata.from_raw(
        {"description_content_type": "text/x-rst; charset=latin-1"}, validate=False
    ).description_content_type


def scenario_from_email_latin1_bytes_in_required_header() -> object:
    return from_email_problems(
        "Metadata-Version: 2.6\nName: café\nVersion: 1.0\n".encode("latin1")
    )


def scenario_from_email_description_in_header_and_body() -> object:
    return from_email_problems(
        "Metadata-Version: 2.6\nName: a\nVersion: 1.0\nDescription: one\n\ntwo\n"
    )


def scenario_from_email_keywords_twice_and_bad_version() -> object:
    return from_email_problems(
        "Metadata-Version: 2.6\nName: a\nVersion: x.y\nKeywords: a\nKeywords: b\n"
    )


def scenario_from_email_unvalidated_reads_first_bad_attribute() -> object:
    meta = Metadata.from_email("Name: ok\nVersion: 1!2.0\nBogus: 1", validate=False)
    return [meta.name, str(meta.version), meta.keywords, meta.metadata_version]


def scenario_as_rfc822_license_with_unicode_line_separator() -> object:
    meta = Metadata.from_raw(
        {
            "metadata_version": "2.6",
            "name": "pkg",
            "version": "1.0",
            "license": "one\u2028two\r\nthree",
        }
    )
    return meta.as_rfc822().as_string()


def scenario_as_rfc822_description_with_crlf_and_unicode() -> object:
    meta = Metadata.from_raw(
        {
            "metadata_version": "2.6",
            "name": "pkg",
            "version": "1.0",
            "description": "From here\r\n\r\ncafé\n",
        }
    )
    return meta.as_rfc822().as_bytes()


def scenario_as_rfc822_keyword_containing_comma() -> object:
    meta = Metadata.from_raw(
        {
            "metadata_version": "2.6",
            "name": "pkg",
            "version": "1.0",
            "keywords": ["a,b", " c "],
        }
    )
    written = meta.as_rfc822().as_string()
    return [written, parsed(written)]


def scenario_header_store_parse_value_of_only_line_breaks() -> object:
    return RFC822Policy().header_store_parse("Key", "\n\r\n\r")


def scenario_message_header_with_tab_and_trailing_space() -> object:
    message = RFC822Message()
    message["Key"] = "a\tb  "
    message["Empty"] = ""
    return [message.as_string(), message.as_bytes()]


def scenario_invalid_metadata_repr_and_reduce_args() -> object:
    exc = InvalidMetadata("project-url", "duplicate label")
    return [repr(exc), exc.field, list(exc.args), list(exc.__reduce__()[1])]
