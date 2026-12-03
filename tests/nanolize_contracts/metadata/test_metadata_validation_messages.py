"""Validation of core metadata: which field is refused, with which message."""

from __future__ import annotations

import pytest

from packaging import licenses, requirements, specifiers, utils, version
from packaging.metadata import ExceptionGroup, InvalidMetadata, Metadata, RawMetadata


def required(metadata_version: str = "2.6") -> RawMetadata:
    return {"metadata_version": metadata_version, "name": "pkg", "version": "1.0"}


def problems(group: BaseException) -> list[tuple[str, str]]:
    """The (field, message) pairs of a group, sorted: their order is not defined."""
    assert isinstance(group, ExceptionGroup)
    found = []
    for exc in group.exceptions:
        assert isinstance(exc, InvalidMetadata)
        found.append((exc.field, str(exc)))
    return sorted(found)


def invalid(raw: RawMetadata, attribute: str) -> InvalidMetadata:
    meta = Metadata.from_raw(raw, validate=False)
    with pytest.raises(InvalidMetadata) as exc_info:
        getattr(meta, attribute)
    return exc_info.value


class TestFromRaw:
    def test_empty_raw_reports_the_three_required_fields(self) -> None:
        with pytest.raises(ExceptionGroup) as exc_info:
            Metadata.from_raw({})

        assert exc_info.value.message == "invalid metadata"
        assert problems(exc_info.value) == [
            ("metadata-version", "None is not a valid metadata version"),
            ("name", "'name' is a required field"),
            ("version", "'version' is a required field"),
        ]

    def test_empty_required_strings_are_reported_as_missing(self) -> None:
        raw: RawMetadata = {"metadata_version": "2.6", "name": "", "version": ""}

        with pytest.raises(ExceptionGroup) as exc_info:
            Metadata.from_raw(raw)

        assert problems(exc_info.value) == [
            ("name", "'name' is a required field"),
            ("version", "'version' is a required field"),
        ]

    def test_invalid_metadata_version_is_reported_with_other_errors(self) -> None:
        raw: RawMetadata = {
            "metadata_version": "2.0",
            "name": "pkg",
            "version": "x y",
            "license_expression": "MIT",
        }

        with pytest.raises(ExceptionGroup) as exc_info:
            Metadata.from_raw(raw)

        assert exc_info.value.message == "invalid metadata"
        assert problems(exc_info.value) == [
            ("metadata-version", "'2.0' is not a valid metadata version"),
            ("version", "'x y' is invalid for 'version'"),
        ]

    def test_unrecognized_key_is_reported_by_its_raw_name(self) -> None:
        raw = required()
        raw["dynamc"] = ["Obsoletes-Dist"]  # type: ignore[typeddict-unknown-key]

        with pytest.raises(ExceptionGroup) as exc_info:
            Metadata.from_raw(raw)

        assert problems(exc_info.value) == [
            ("dynamc", "unrecognized field: 'dynamc'")
        ]

    @pytest.mark.parametrize(
        ("key", "value", "header", "added", "before"),
        [
            ("supported_platforms", ["linux"], "supported-platform", "1.1", "1.0"),
            ("classifiers", ["A :: B"], "classifier", "1.1", "1.0"),
            ("requires_python", ">=3", "requires-python", "1.2", "1.1"),
            ("project_urls", {"a": "b"}, "project-url", "1.2", "1.1"),
            ("provides_extra", ["pdf"], "provides-extra", "2.1", "1.2"),
            ("description_content_type", "text/plain", "description-content-type",
             "2.1", "1.2"),
            ("dynamic", ["keywords"], "dynamic", "2.2", "2.1"),
            ("license_expression", "MIT", "license-expression", "2.4", "2.3"),
            ("license_files", ["LICENSE"], "license-file", "2.4", "2.3"),
            ("import_names", ["pkg"], "import-name", "2.5", "2.4"),
            ("import_namespaces", ["ns"], "import-namespace", "2.5", "2.4"),
        ],
    )
    def test_field_is_accepted_from_the_version_that_introduced_it(
        self, key: str, value: object, header: str, added: str, before: str
    ) -> None:
        accepted = required(added)
        accepted[key] = value  # type: ignore[literal-required]
        refused = required(before)
        refused[key] = value  # type: ignore[literal-required]

        meta = Metadata.from_raw(accepted)
        with pytest.raises(ExceptionGroup) as exc_info:
            Metadata.from_raw(refused)

        assert meta.metadata_version == added
        assert getattr(meta, key) is not None
        assert problems(exc_info.value) == [
            (header, f"{header} introduced in metadata version {added}, not {before}")
        ]

    def test_every_too_new_field_is_reported(self) -> None:
        raw = required("2.3")
        raw["license_expression"] = "MIT"
        raw["license_files"] = ["a"]
        raw["import_names"] = ["a"]

        with pytest.raises(ExceptionGroup) as exc_info:
            Metadata.from_raw(raw)

        assert problems(exc_info.value) == [
            ("import-name", "import-name introduced in metadata version 2.5, not 2.3"),
            (
                "license-expression",
                "license-expression introduced in metadata version 2.4, not 2.3",
            ),
            (
                "license-file",
                "license-file introduced in metadata version 2.4, not 2.3",
            ),
        ]

    def test_oldest_version_accepts_its_own_fields(self) -> None:
        raw = required("1.0")
        raw["platforms"] = ["any"]
        raw["summary"] = "short"
        raw["keywords"] = ["a", "b"]
        raw["author"] = "Somebody"
        raw["license"] = "MIT"

        meta = Metadata.from_raw(raw)

        assert meta.metadata_version == "1.0"
        assert meta.platforms == ["any"]
        assert meta.summary == "short"
        assert meta.keywords == ["a", "b"]
        assert meta.author == "Somebody"
        assert meta.license == "MIT"
        assert meta.requires_python is None

    def test_values_are_enriched(self) -> None:
        raw = required()
        raw["requires_python"] = ">=3.8"
        raw["requires_dist"] = ["a>=1", 'b; os_name == "nt"']
        raw["provides_extra"] = ["Foo_Bar", "a.b"]
        raw["license_expression"] = "mit or apache-2.0"
        raw["dynamic"] = ["Keywords", "HOME-PAGE"]

        meta = Metadata.from_raw(raw)

        assert isinstance(meta.version, version.Version)
        assert meta.version == version.Version("1.0")
        assert meta.name == "pkg"
        assert meta.requires_python == specifiers.SpecifierSet(">=3.8")
        assert meta.requires_dist == [
            requirements.Requirement("a>=1"),
            requirements.Requirement('b; os_name == "nt"'),
        ]
        assert meta.provides_extra == ["foo-bar", "a-b"]
        assert meta.license_expression == "MIT OR Apache-2.0"
        assert meta.dynamic == ["keywords", "home-page"]

    def test_empty_values_that_are_valid(self) -> None:
        raw: RawMetadata = {
            "requires_python": "",
            "dynamic": [],
            "license_files": [],
            "requires_dist": [],
            "provides_extra": [],
        }

        meta = Metadata.from_raw(raw, validate=False)

        assert meta.requires_python == specifiers.SpecifierSet("")
        assert meta.dynamic == []
        assert meta.license_files == []
        assert meta.requires_dist == []
        assert meta.provides_extra == []

    def test_later_changes_to_the_raw_dict_are_not_seen(self) -> None:
        raw = required()
        meta = Metadata.from_raw(raw, validate=False)

        raw["name"] = "changed"
        raw["summary"] = "added later"

        assert meta.name == "pkg"
        assert meta.summary is None

    def test_without_validation_errors_wait_for_the_attribute(self) -> None:
        raw: RawMetadata = {"name": "-bad-", "version": "1.0", "summary": "ok"}

        meta = Metadata.from_raw(raw, validate=False)

        assert meta.summary == "ok"
        assert meta.version == version.Version("1.0")
        with pytest.raises(InvalidMetadata) as first:
            meta.name  # noqa: B018
        with pytest.raises(InvalidMetadata) as second:
            meta.name  # noqa: B018
        assert str(first.value) == "'-bad-' is invalid for 'name'"
        assert str(second.value) == "'-bad-' is invalid for 'name'"
        # The failure leaves the other attributes as they were.
        assert meta.summary == "ok"
        assert meta.version == version.Version("1.0")


class TestAttributeErrors:
    @pytest.mark.parametrize(
        ("raw", "attribute", "field", "message"),
        [
            ({}, "metadata_version", "metadata-version",
             "None is not a valid metadata version"),
            ({"metadata_version": "2.7"}, "metadata_version", "metadata-version",
             "'2.7' is not a valid metadata version"),
            ({}, "name", "name", "'name' is a required field"),
            ({"name": ""}, "name", "name", "'name' is a required field"),
            ({}, "version", "version", "'version' is a required field"),
            ({"summary": "a\nb"}, "summary", "summary",
             "'summary' must be a single line"),
            ({"description_content_type": "text/plain; charset=ascii"},
             "description_content_type", "description-content-type",
             "'description-content-type' can only specify the UTF-8 charset, "
             "not 'ascii'"),
            ({"dynamic": ["Name"]}, "dynamic", "dynamic",
             "'name' is not allowed as a dynamic field"),
            ({"dynamic": ["Keywords", "NotReal"]}, "dynamic", "dynamic",
             "'notreal' is not a valid dynamic field"),
            ({"license_files": ["../LICENSE"]}, "license_files", "license-file",
             "'../LICENSE' is invalid for 'license-file', "
             "parent directory indicators are not allowed"),
            ({"license_files": ["ok", "licenses/*"]}, "license_files", "license-file",
             "'licenses/*' is invalid for 'license-file', paths must be resolved"),
            ({"license_files": ["/abs"]}, "license_files", "license-file",
             "'/abs' is invalid for 'license-file', paths must be relative"),
            ({"license_files": ["C:LICENSE"]}, "license_files", "license-file",
             "'C:LICENSE' is invalid for 'license-file', paths must be relative"),
            ({"license_files": ["licenses\\LICENSE"]}, "license_files",
             "license-file",
             "'licenses\\\\LICENSE' is invalid for 'license-file', "
             "paths must use '/' delimiter"),
            ({"import_names": ["not-valid"]}, "import_names", "import-name",
             "'not-valid' is invalid for 'import-name'; "
             "'not-valid' is not a valid identifier"),
            ({"import_names": ["a.class"]}, "import_names", "import-name",
             "'a.class' is invalid for 'import-name'; 'class' is a keyword"),
            ({"import_names": ["a."]}, "import_names", "import-name",
             "'a.' is invalid for 'import-name'; '' is not a valid identifier"),
            ({"import_names": ["stuff; extra"]}, "import_names", "import-name",
             "'stuff; extra' is invalid for 'import-name'; "
             "the only valid option is 'private'"),
            ({"import_names": ["a ;private "]}, "import_names", "import-name",
             "'a ;private ' is invalid for 'import-name'; "
             "the only valid option is 'private'"),
            ({"import_namespaces": ["ok", "x-y"]}, "import_namespaces",
             "import-namespace",
             "'x-y' is invalid for 'import-namespace'; "
             "'x-y' is not a valid identifier"),
        ],
    )
    def test_message_without_cause(
        self, raw: RawMetadata, attribute: str, field: str, message: str
    ) -> None:
        exc = invalid(raw, attribute)

        assert exc.field == field
        assert str(exc) == message
        assert exc.__cause__ is None

    @pytest.mark.parametrize(
        ("raw", "attribute", "field", "message", "cause"),
        [
            ({"name": "-x"}, "name", "name", "'-x' is invalid for 'name'",
             utils.InvalidName),
            ({"version": "a.b"}, "version", "version",
             "'a.b' is invalid for 'version'", version.InvalidVersion),
            ({"provides_extra": ["pdf", "-Not-Valid", "ok"]}, "provides_extra",
             "provides-extra", "'-Not-Valid' is invalid for 'provides-extra'",
             utils.InvalidName),
            ({"requires_python": "NotReal"}, "requires_python", "requires-python",
             "'NotReal' is invalid for 'requires-python'",
             specifiers.InvalidSpecifier),
            ({"requires_dist": ["pkginfo", "-not-real"]}, "requires_dist",
             "requires-dist", "'-not-real' is invalid for 'requires-dist'",
             requirements.InvalidRequirement),
            ({"license_expression": "Use-it-after-midnight"}, "license_expression",
             "license-expression",
             "'Use-it-after-midnight' is invalid for 'license-expression'",
             licenses.InvalidLicenseExpression),
            ({"license_expression": ""}, "license_expression", "license-expression",
             "'' is invalid for 'license-expression'",
             licenses.InvalidLicenseExpression),
        ],
    )
    def test_message_with_cause(
        self,
        raw: RawMetadata,
        attribute: str,
        field: str,
        message: str,
        cause: type[Exception],
    ) -> None:
        exc = invalid(raw, attribute)

        assert exc.field == field
        assert str(exc) == message
        assert isinstance(exc.__cause__, cause)

    def test_unsupported_content_type_names_the_given_value(self) -> None:
        exc = invalid(
            {"description_content_type": "application/json"},
            "description_content_type",
        )

        # The accepted types are listed between the two parts, in no fixed order.
        message = str(exc)
        assert exc.field == "description-content-type"
        assert message.startswith("'description-content-type' must be one of [")
        assert message.endswith("], not 'application/json'")
        for content_type in ("'text/plain'", "'text/x-rst'", "'text/markdown'"):
            assert content_type in message

    def test_markdown_variant_is_case_sensitive(self) -> None:
        exc = invalid(
            {"description_content_type": "text/markdown; variant=gfm"},
            "description_content_type",
        )

        message = str(exc)
        assert exc.field == "description-content-type"
        assert message.startswith(
            "valid Markdown variants for 'description-content-type' are ["
        )
        assert message.endswith("], not 'gfm'")
        assert "'GFM'" in message
        assert "'CommonMark'" in message

    def test_variant_is_only_checked_for_markdown(self) -> None:
        value = "text/x-rst; variant=whatever"
        meta = Metadata.from_raw({"description_content_type": value}, validate=False)

        assert meta.description_content_type == value

    @pytest.mark.parametrize("value", ["a ; private", "a;  private", "a.b_c;private"])
    def test_private_marker_spacing_that_is_accepted(self, value: str) -> None:
        meta = Metadata.from_raw({"import_names": [value]}, validate=False)

        assert meta.import_names == [value]


class TestFromEmail:
    def test_unknown_header_and_missing_required_fields(self) -> None:
        with pytest.raises(ExceptionGroup) as exc_info:
            Metadata.from_email("Hello: PyPA")

        assert exc_info.value.message == "invalid or unparsed metadata"
        assert problems(exc_info.value) == [
            ("hello", "unrecognized field: 'hello'"),
            ("metadata-version", "None is not a valid metadata version"),
            ("name", "'name' is a required field"),
            ("version", "'version' is a required field"),
        ]

    def test_repeated_single_use_header_has_invalid_data(self) -> None:
        with pytest.raises(ExceptionGroup) as exc_info:
            Metadata.from_email(
                "Metadata-Version: 2.6\nName: a\nName: b\nVersion: 1.0\n"
            )

        assert exc_info.value.message == "invalid or unparsed metadata"
        assert problems(exc_info.value) == [("name", "'name' has invalid data")]

    def test_duplicate_project_url_labels_have_invalid_data(self) -> None:
        with pytest.raises(ExceptionGroup) as exc_info:
            Metadata.from_email(
                "Metadata-Version: 2.6\nName: a\nVersion: 1.0\n"
                "Project-URL: A, B\nProject-URL: A, C\n"
            )

        assert problems(exc_info.value) == [
            ("project-url", "'project-url' has invalid data")
        ]

    def test_header_newer_than_the_metadata_version(self) -> None:
        with pytest.raises(ExceptionGroup) as exc_info:
            Metadata.from_email(
                "Metadata-Version: 1.0\nName: a\nVersion: 1.0\nRequires-Python: >=3\n"
            )

        assert exc_info.value.message == "invalid or unparsed metadata"
        assert problems(exc_info.value) == [
            (
                "requires-python",
                "requires-python introduced in metadata version 1.2, not 1.0",
            )
        ]

    def test_without_validation_unparsed_headers_are_dropped(self) -> None:
        meta = Metadata.from_email(
            "Metadata-Version: 2.6\nName: a\nName: b\nHello: x\nVersion: 1.0\n",
            validate=False,
        )

        assert meta.metadata_version == "2.6"
        assert meta.version == version.Version("1.0")
        with pytest.raises(InvalidMetadata) as exc_info:
            meta.name  # noqa: B018
        assert exc_info.value.field == "name"
        assert str(exc_info.value) == "'name' is a required field"

    @pytest.mark.parametrize("encode", [False, True])
    def test_valid_document_from_str_and_bytes(self, encode: bool) -> None:
        text = (
            "Metadata-Version: 2.6\n"
            "Name: cafe\n"
            "Version: 1.0.post1\n"
            "Author: Zié\n"
            "Keywords: a, b\n"
            "Requires-Dist: dep>=2\n"
            "Project-URL: Home, https://example.com\n"
            "Import-Name:\n"
            "\n"
            "Body é\n"
        )
        data: str | bytes = text.encode() if encode else text

        meta = Metadata.from_email(data)

        assert isinstance(meta, Metadata)
        assert meta.name == "cafe"
        assert meta.version == version.Version("1.0.post1")
        assert meta.author == "Zié"
        assert meta.keywords == ["a", "b"]
        assert meta.requires_dist == [requirements.Requirement("dep>=2")]
        assert meta.project_urls == {"Home": "https://example.com"}
        assert meta.import_names == []
        assert meta.description == "Body é\n"
        assert meta.summary is None
