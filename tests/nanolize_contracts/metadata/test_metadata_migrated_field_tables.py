"""Field-by-field parsing of core metadata headers, and optional attributes.

These stand for tests of tests/test_metadata.py that took their field names from
private tables of packaging.metadata; the names are written out here instead.
"""

from __future__ import annotations

import pytest

from packaging import metadata

# Raw key -> email header, for every core metadata field.
RAW_TO_EMAIL = {
    "author": "author",
    "author_email": "author-email",
    "classifiers": "classifier",
    "description": "description",
    "description_content_type": "description-content-type",
    "download_url": "download-url",
    "dynamic": "dynamic",
    "home_page": "home-page",
    "import_names": "import-name",
    "import_namespaces": "import-namespace",
    "keywords": "keywords",
    "license": "license",
    "license_expression": "license-expression",
    "license_files": "license-file",
    "maintainer": "maintainer",
    "maintainer_email": "maintainer-email",
    "metadata_version": "metadata-version",
    "name": "name",
    "obsoletes": "obsoletes",
    "obsoletes_dist": "obsoletes-dist",
    "platforms": "platform",
    "project_urls": "project-url",
    "provides": "provides",
    "provides_dist": "provides-dist",
    "provides_extra": "provides-extra",
    "requires": "requires",
    "requires_dist": "requires-dist",
    "requires_external": "requires-external",
    "requires_python": "requires-python",
    "summary": "summary",
    "supported_platforms": "supported-platform",
    "version": "version",
}

# Fields that hold one string.
STRING_FIELDS = [
    "author",
    "author_email",
    "description",
    "description_content_type",
    "download_url",
    "home_page",
    "license",
    "license_expression",
    "maintainer",
    "maintainer_email",
    "metadata_version",
    "name",
    "requires_python",
    "summary",
    "version",
]

# Fields that may be given several times.
LIST_FIELDS = [
    "classifiers",
    "dynamic",
    "import_names",
    "import_namespaces",
    "license_files",
    "obsoletes",
    "obsoletes_dist",
    "platforms",
    "provides",
    "provides_dist",
    "provides_extra",
    "requires",
    "requires_dist",
    "requires_external",
    "supported_platforms",
]

REQUIRED_FIELDS = {"metadata_version", "name", "version"}

OPTIONAL_FIELDS = sorted(RAW_TO_EMAIL.keys() - REQUIRED_FIELDS)


class TestRawMetadata:
    @pytest.mark.parametrize("raw_field", STRING_FIELDS)
    def test_non_repeating_fields_only_once(self, raw_field: str) -> None:
        data = "VaLuE"
        header_field = RAW_TO_EMAIL[raw_field]
        single_header = f"{header_field}: {data}"
        raw, unparsed = metadata.parse_email(single_header)
        assert not unparsed
        assert len(raw) == 1
        assert raw_field in raw
        assert raw[raw_field] == data  # type: ignore[literal-required]

    @pytest.mark.parametrize("raw_field", STRING_FIELDS)
    def test_non_repeating_fields_repeated(self, raw_field: str) -> None:
        header_field = RAW_TO_EMAIL[raw_field]
        data = "VaLuE"
        single_header = f"{header_field}: {data}"
        repeated_header = "\n".join([single_header] * 2)
        raw, unparsed = metadata.parse_email(repeated_header)
        assert not raw
        assert len(unparsed) == 1
        assert header_field in unparsed
        assert unparsed[header_field] == [data] * 2

    @pytest.mark.parametrize("raw_field", LIST_FIELDS)
    def test_repeating_fields_only_once(self, raw_field: str) -> None:
        data = "VaLuE"
        header_field = RAW_TO_EMAIL[raw_field]
        single_header = f"{header_field}: {data}"
        raw, unparsed = metadata.parse_email(single_header)
        assert not unparsed
        assert len(raw) == 1
        assert raw_field in raw
        assert raw[raw_field] == [data]  # type: ignore[literal-required]

    @pytest.mark.parametrize("raw_field", LIST_FIELDS)
    def test_repeating_fields_repeated(self, raw_field: str) -> None:
        header_field = RAW_TO_EMAIL[raw_field]
        data = "VaLuE"
        single_header = f"{header_field}: {data}"
        repeated_header = "\n".join([single_header] * 2)
        raw, unparsed = metadata.parse_email(repeated_header)
        assert not unparsed
        assert len(raw) == 1
        assert raw_field in raw
        assert raw[raw_field] == [data] * 2  # type: ignore[literal-required]


class TestMetadata:
    @pytest.mark.parametrize("field_name", OPTIONAL_FIELDS)
    def test_optional_defaults_to_none(self, field_name: str) -> None:
        meta = metadata.Metadata.from_raw({}, validate=False)
        assert getattr(meta, field_name) is None
