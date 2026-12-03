"""Writing core metadata: RFC822Policy, RFC822Message, Metadata.as_rfc822."""

from __future__ import annotations

import copy
import email.message
import email.policy

import pytest

from packaging.metadata import (
    InvalidMetadata,
    Metadata,
    RawMetadata,
    RFC822Message,
    RFC822Policy,
    parse_email,
)


class TestInvalidMetadata:
    def test_field_and_message(self) -> None:
        exc = InvalidMetadata("requires-dist", "'-x' is invalid for 'requires-dist'")

        assert isinstance(exc, ValueError)
        assert exc.field == "requires-dist"
        assert exc.args == ("'-x' is invalid for 'requires-dist'",)
        assert str(exc) == "'-x' is invalid for 'requires-dist'"

    def test_empty_message(self) -> None:
        exc = InvalidMetadata("name", "")

        assert exc.field == "name"
        assert exc.args == ("",)
        assert str(exc) == ""

    def test_reduce_names_the_class_with_field_and_message(self) -> None:
        exc = InvalidMetadata("version", "bad")

        assert exc.__reduce__() == (InvalidMetadata, ("version", "bad"))

    def test_reduce_of_a_subclass_names_the_subclass(self) -> None:
        class CustomInvalid(InvalidMetadata):
            pass

        exc = CustomInvalid("name", "worse")

        assert exc.__reduce__() == (CustomInvalid, ("name", "worse"))

    def test_copy_keeps_field_and_message(self) -> None:
        exc = InvalidMetadata("version", "bad")

        duplicate = copy.copy(exc)

        assert isinstance(duplicate, InvalidMetadata)
        assert duplicate.field == "version"
        assert duplicate.args == ("bad",)
        assert str(duplicate) == "bad"


class TestRFC822Policy:
    @pytest.mark.parametrize(
        ("name", "value", "expected"),
        [
            ("X", "plain", "plain"),
            ("", "", ""),
            ("ItemB", "V1\nV2\r\nV3\rV4", "V1\n       V2\n       V3\n       V4"),
            ("Ab", "x\n", "x\n    "),
            ("Ab", "x\n\ny", "x\n    \n    y"),
            ("Ab", "x\n\ry", "x\n    \n    y"),
            ("Name", "x\vy", "x\n      y"),
            ("Name", "x\x85y", "x\n      y"),
            ("", "a\nb", "a\n  b"),
        ],
    )
    def test_header_store_parse_indents_continuation_lines(
        self, name: str, value: str, expected: str
    ) -> None:
        policy = RFC822Policy()

        assert policy.header_store_parse(name, value) == (name, expected)

    def test_is_an_email_policy_with_the_documented_defaults(self) -> None:
        policy = RFC822Policy()

        assert isinstance(policy, email.policy.EmailPolicy)
        assert policy.utf8 is True
        assert policy.mangle_from_ is False
        assert policy.max_line_length == 0
        assert policy.header_store_parse("K", "v") == ("K", "v")

    def test_keyword_arguments_override_the_defaults(self) -> None:
        policy = RFC822Policy(linesep="\r\n")
        message = RFC822Message()
        message["License"] = "a\nb"
        message.set_payload("text\n")

        assert policy.linesep == "\r\n"
        assert policy.utf8 is True
        assert (
            message.as_bytes(policy=policy)
            == b"License: a\r\n         b\r\n\r\ntext\r\n"
        )


class TestRFC822Message:
    def test_new_message_is_empty_and_uses_the_policy(self) -> None:
        message = RFC822Message()

        assert isinstance(message, email.message.EmailMessage)
        assert isinstance(message.policy, RFC822Policy)
        assert message.items() == []
        assert message.get_payload() is None
        assert message.as_string() == "\n"
        assert message.as_bytes() == b"\n"

    def test_as_bytes_encodes_headers_and_body_as_utf8(self) -> None:
        message = RFC822Message()
        message["Author"] = "Zié"
        message.set_payload("é 👋\n")

        expected = b"Author: Zi\xc3\xa9\n\n\xc3\xa9 \xf0\x9f\x91\x8b\n"
        assert message.as_bytes() == expected
        assert message.as_bytes() == message.as_string().encode("utf-8")
        assert bytes(message) == message.as_bytes()

    def test_long_lines_are_not_wrapped(self) -> None:
        value = "x" * 120 + " " + "y" * 120
        message = RFC822Message()
        message["Summary"] = value

        assert message.as_bytes() == b"Summary: " + value.encode("ascii") + b"\n\n"

    def test_from_lines_in_the_body_are_not_mangled(self) -> None:
        message = RFC822Message()
        message["Subject"] = "From x"
        message.set_payload("From y\n>From z\n")

        assert message.as_bytes() == b"Subject: From x\n\nFrom y\n>From z\n"

    def test_repeated_header_names_are_all_written_in_order(self) -> None:
        message = RFC822Message()
        message["A"] = "v"
        message["b"] = "x"
        message["a"] = "w"

        assert message.items() == [("A", "v"), ("b", "x"), ("a", "w")]
        assert message.get_all("a") == ["v", "w"]
        assert message.as_bytes() == b"A: v\nb: x\na: w\n\n"

    def test_as_bytes_with_unixfrom_adds_an_envelope_line(self) -> None:
        message = RFC822Message()
        message["Name"] = "pkg"

        with_envelope = message.as_bytes(unixfrom=True)
        positional = message.as_bytes(True)  # noqa: FBT003

        first_line, _, rest = with_envelope.partition(b"\n")
        assert first_line.startswith(b"From ")
        assert rest == b"Name: pkg\n\n"
        assert positional.partition(b"\n")[2] == b"Name: pkg\n\n"
        assert message.as_bytes(unixfrom=False) == b"Name: pkg\n\n"

    def test_as_bytes_with_another_policy(self) -> None:
        message = RFC822Message()
        message["Author"] = "Zié"
        message["License"] = "a\nb"
        message.set_payload("From me\né\n")
        policy = RFC822Policy(linesep="\r\n")
        expected = (
            b"Author: Zi\xc3\xa9\r\nLicense: a\r\n         b\r\n"
            b"\r\nFrom me\r\n\xc3\xa9\r\n"
        )

        assert message.as_bytes(policy=policy) == expected
        assert message.as_bytes(False, policy) == expected  # noqa: FBT003
        # The message's own policy is used again afterwards.
        assert (
            message.as_bytes()
            == b"Author: Zi\xc3\xa9\nLicense: a\n         b\n\nFrom me\n\xc3\xa9\n"
        )


def full_raw() -> RawMetadata:
    # Keys are deliberately not in the order in which they are written.
    return {
        "obsoletes": ["o"],
        "provides": ["p"],
        "requires": ["r"],
        "obsoletes_dist": ["od"],
        "provides_dist": ["pd"],
        "project_urls": {"b": "2", "a": "1"},
        "requires_external": ["re"],
        "requires_python": ">=3.8,<4",
        "maintainer": "mt",
        "author": "au",
        "download_url": "du",
        "home_page": "hp",
        "keywords": ["x", "y z"],
        "description": "D\n",
        "supported_platforms": ["sp"],
        "platforms": ["plat"],
        "dynamic": ["Obsoletes"],
        "version": "1.2.3",
        "name": "Hello",
        "metadata_version": "2.3",
    }


class TestAsRFC822:
    def test_headers_follow_the_fixed_field_order(self) -> None:
        message = Metadata.from_raw(full_raw()).as_rfc822()

        assert isinstance(message, RFC822Message)
        assert message.items() == [
            ("metadata-version", "2.3"),
            ("name", "Hello"),
            ("version", "1.2.3"),
            ("dynamic", "obsoletes"),
            ("platform", "plat"),
            ("supported-platform", "sp"),
            ("keywords", "x,y z"),
            ("home-page", "hp"),
            ("download-url", "du"),
            ("author", "au"),
            ("maintainer", "mt"),
            ("requires-python", "<4,>=3.8"),
            ("requires-external", "re"),
            ("project-url", "b, 2"),
            ("project-url", "a, 1"),
            ("provides-dist", "pd"),
            ("obsoletes-dist", "od"),
            ("requires", "r"),
            ("provides", "p"),
            ("obsoletes", "o"),
        ]
        assert message.get_payload() == "D\n"

    def test_written_bytes_parse_back_to_the_same_raw_metadata(self) -> None:
        written = Metadata.from_raw(full_raw()).as_rfc822().as_bytes()

        raw, unparsed = parse_email(written)
        again = Metadata.from_email(written).as_rfc822().as_bytes()

        expected = dict(full_raw())
        expected["dynamic"] = ["obsoletes"]
        expected["requires_python"] = "<4,>=3.8"
        assert unparsed == {}
        assert raw == expected
        assert again == written

    def test_empty_values_that_are_written_and_that_are_not(self) -> None:
        raw: RawMetadata = {
            "metadata_version": "2.6",
            "name": "x",
            "version": "1",
            "keywords": [],
            "classifiers": [],
            "project_urls": {},
            "import_names": [],
            "import_namespaces": [],
            "description": "",
        }

        message = Metadata.from_raw(raw).as_rfc822()

        assert message.items() == [
            ("metadata-version", "2.6"),
            ("name", "x"),
            ("version", "1"),
            ("keywords", ""),
            ("import-name", ""),
        ]
        assert message.get_payload() == ""
        assert (
            message.as_string()
            == "metadata-version: 2.6\nname: x\nversion: 1\nkeywords: \n"
            "import-name: \n\n"
        )

    def test_enriched_values_are_written_in_their_normalized_form(self) -> None:
        raw: RawMetadata = {
            "metadata_version": "2.6",
            "name": "Some_Name",
            "version": "1.0.0-POST1",
            "provides_extra": ["Foo_Bar"],
            "license_expression": "mit or apache-2.0",
            "requires_dist": ["Dep >= 2 ; os_name == 'nt'"],
            "dynamic": ["Keywords"],
        }

        message = Metadata.from_raw(raw).as_rfc822()

        assert message.as_string() == (
            "metadata-version: 2.6\n"
            "name: Some_Name\n"
            "version: 1.0.0.post1\n"
            "dynamic: keywords\n"
            "license-expression: MIT OR Apache-2.0\n"
            'requires-dist: Dep>=2; os_name == "nt"\n'
            "provides-extra: foo-bar\n"
            "\n"
        )

    def test_each_call_builds_a_new_message(self) -> None:
        meta = Metadata.from_raw(
            {"metadata_version": "2.6", "name": "pkg", "version": "1.0"}
        )

        first = meta.as_rfc822()
        first["extra-header"] = "added by the caller"
        first.set_payload("changed")
        second = meta.as_rfc822()

        assert first.as_bytes() == (
            b"metadata-version: 2.6\nname: pkg\nversion: 1.0\n"
            b"extra-header: added by the caller\n\nchanged"
        )
        assert second.as_bytes() == (
            b"metadata-version: 2.6\nname: pkg\nversion: 1.0\n\n"
        )

    def test_invalid_field_is_reported_when_writing_unvalidated_metadata(self) -> None:
        meta = Metadata.from_raw(
            {"metadata_version": "2.6", "name": "pkg", "version": "not a version"},
            validate=False,
        )

        with pytest.raises(InvalidMetadata) as exc_info:
            meta.as_rfc822()

        assert exc_info.value.field == "version"
        assert str(exc_info.value) == "'not a version' is invalid for 'version'"
