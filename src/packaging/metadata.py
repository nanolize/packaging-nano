from __future__ import annotations

__lazy_modules__ = {
    "email.header",
    "email.parser",
    "keyword",
    "pathlib",
    f"{__spec__.parent}",
    f"{__spec__.parent}.errors",
}

import email.header
import email.message
import email.parser
import email.policy
import keyword
import pathlib
import re
import typing
from typing import Any, Generic, Literal, TypedDict, cast

from . import licenses, requirements, specifiers, utils
from . import version as version_module
from .errors import ExceptionGroup

if typing.TYPE_CHECKING:
    from collections.abc import Callable

    from .licenses import NormalizedLicenseExpression
    from .version import Version

T = typing.TypeVar("T")

__all__ = [
    "ExceptionGroup",
    "InvalidMetadata",
    "Metadata",
    "RFC822Message",
    "RFC822Policy",
    "RawMetadata",
    "parse_email",
]


def __dir__() -> list[str]:
    return __all__


class InvalidMetadata(ValueError):
    field: str

    def __init__(self, field: str, message: str) -> None:
        self.field = field
        super().__init__(message)

    def __reduce__(self) -> tuple[type[InvalidMetadata], tuple[str, str]]:
        return (self.__class__, (self.field, self.args[0]))


class RawMetadata(TypedDict, total=False):
    metadata_version: str
    name: str
    version: str
    platforms: list[str]
    summary: str
    description: str
    keywords: list[str]
    home_page: str
    author: str
    author_email: str
    license: str
    supported_platforms: list[str]
    download_url: str
    classifiers: list[str]
    requires: list[str]
    provides: list[str]
    obsoletes: list[str]
    maintainer: str
    maintainer_email: str
    requires_dist: list[str]
    provides_dist: list[str]
    obsoletes_dist: list[str]
    requires_python: str
    requires_external: list[str]
    project_urls: dict[str, str]
    description_content_type: str
    provides_extra: list[str]
    dynamic: list[str]
    license_expression: str
    license_files: list[str]
    import_names: list[str]
    import_namespaces: list[str]


_STRING_FIELDS = {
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
}

_LIST_FIELDS = {
    "classifiers",
    "dynamic",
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
    "import_names",
    "import_namespaces",
}

# A header is its key with dashes, in the singular but for these four.
_PLURAL_HEADERS = {"keywords", "obsoletes", "provides", "requires"}
_RAW_TO_EMAIL_MAPPING = {
    raw: raw.replace("_", "-").removesuffix("" if raw in _PLURAL_HEADERS else "s")
    for raw in sorted(_STRING_FIELDS | _LIST_FIELDS | {"keywords", "project_urls"})
}
_EMAIL_TO_RAW_MAPPING = {email: raw for raw, email in _RAW_TO_EMAIL_MAPPING.items()}


def _parse_keywords(data: str) -> list[str]:
    return [k.strip() for k in data.split(",")]


def _parse_project_urls(data: list[str]) -> dict[str, str]:
    urls: dict[str, str] = {}
    for pair in data:
        label, _, url = pair.partition(",")
        label = label.strip()
        if label in urls:
            raise KeyError("duplicate labels in project urls")
        urls[label] = url.strip()
    return urls


def _get_payload(msg: email.message.Message, source: bytes | str) -> str:
    if isinstance(source, str):
        payload = msg.get_payload()
        if not isinstance(payload, str):
            raise ValueError("payload is not a string")  # noqa: TRY004
        return payload
    bpayload = msg.get_payload(decode=True)
    try:
        if isinstance(bpayload, bytes):
            return bpayload.decode("utf8", "strict")
    except UnicodeDecodeError:
        pass
    raise ValueError("payload in an invalid encoding")


_LINE_BOUNDARY_RE = re.compile(r"\r\n|[\n\r\v\f\x1c\x1d\x1e\x85  ]")


class RFC822Policy(email.policy.EmailPolicy):
    utf8 = True
    mangle_from_ = False
    max_line_length = 0

    def header_store_parse(self, name: str, value: str) -> tuple[str, str]:
        indent = " " * (len(name) + 2)
        return (name, _LINE_BOUNDARY_RE.sub("\n" + indent, value))


class RFC822Message(email.message.EmailMessage):
    def __init__(self) -> None:
        super().__init__(policy=RFC822Policy())

    def as_bytes(
        self, unixfrom: bool = False, policy: email.policy.Policy | None = None
    ) -> bytes:
        return self.as_string(unixfrom, policy=policy).encode("utf-8")


def parse_email(data: bytes | str) -> tuple[RawMetadata, dict[str, list[str]]]:
    """The second dict holds, by lower-case header, what is unknown, does not
    parse or decode, or repeats a single-use field."""
    raw: dict[str, Any] = {}
    unparsed: dict[str, list[str]] = {}
    policy = email.policy.compat32
    if isinstance(data, str):
        parsed = email.parser.Parser(policy=policy).parsestr(data)
    else:
        parsed = email.parser.BytesParser(policy=policy).parsebytes(data)

    for name in {key.lower() for key in parsed.keys()}:
        value = []
        valid_encoding = True
        for header in parsed.get_all(name) or []:
            if isinstance(header, email.header.Header):
                # Undecodable bytes surface as a Header: keep them readable as
                # latin1 and report the field as unparsed.
                chunks: list[tuple[bytes, str | None]] = []
                for binary, _ in email.header.decode_header(header):
                    try:
                        binary.decode("utf8", "strict")
                        chunks.append((binary, "utf8"))
                    except UnicodeDecodeError:
                        chunks.append((binary, "latin1"))
                        valid_encoding = False
                header = str(email.header.make_header(chunks))
            value.append(header)

        raw_name = _EMAIL_TO_RAW_MAPPING.get(name)
        if not valid_encoding or raw_name is None:
            unparsed[name] = value
        elif raw_name in _STRING_FIELDS and len(value) == 1:
            raw[raw_name] = value[0]
        elif raw_name == "import_names" and value == [""]:
            raw[raw_name] = []
        elif raw_name in _LIST_FIELDS:
            raw[raw_name] = value
        elif raw_name == "keywords" and len(value) == 1:
            raw[raw_name] = _parse_keywords(value[0])
        elif raw_name == "project_urls":
            try:
                raw[raw_name] = _parse_project_urls(value)
            except KeyError:
                unparsed[name] = value
        else:
            unparsed[name] = value

    try:
        payload = _get_payload(parsed, data)
    except ValueError:
        unparsed.setdefault("description", []).append(
            parsed.get_payload(decode=isinstance(data, bytes))  # type: ignore[call-overload]
        )
    else:
        if payload:
            if "description" in raw:
                unparsed.setdefault("description", []).extend(
                    [raw.pop("description"), payload]
                )
            elif "description" in unparsed:
                unparsed["description"].append(payload)
            else:
                raw["description"] = payload

    return cast("RawMetadata", raw), unparsed


_VALID_METADATA_VERSIONS = ["1.0", "1.1", "1.2", "2.1", "2.2", "2.3", "2.4", "2.5", "2.6"]
_MetadataVersion = Literal[
    "1.0", "1.1", "1.2", "2.1", "2.2", "2.3", "2.4", "2.5", "2.6"
]

_REQUIRED_ATTRS = frozenset(["metadata_version", "name", "version"])


class _Validator(Generic[T]):
    """Descriptor that on first access moves the value out of the instance's
    ``_raw``, through ``_process_<name>`` when there is one, into its ``__dict__``."""

    name: str
    raw_name: str
    added: _MetadataVersion

    def __init__(self, *, added: _MetadataVersion = "1.0") -> None:
        self.added = added

    def __set_name__(self, _owner: Metadata, name: str) -> None:
        self.name = name
        self.raw_name = _RAW_TO_EMAIL_MAPPING[name]

    def __get__(self, instance: Metadata, _owner: type[Metadata]) -> T:
        value: Any = instance._raw.get(self.name)
        if self.name in _REQUIRED_ATTRS or value is not None:
            converter = getattr(self, f"_process_{self.name}", None)
            if converter is not None:
                value = converter(value)
        instance.__dict__[self.name] = value
        instance._raw.pop(self.name, None)  # type: ignore[misc]
        return cast("T", value)

    def _invalid_metadata(
        self, msg: str, cause: Exception | None = None
    ) -> InvalidMetadata:
        exc = InvalidMetadata(self.raw_name, msg)
        exc.__cause__ = cause
        return exc

    def _convert(
        self,
        value: str,
        convert: Callable[[str], Any],
        errors: type[Exception],
        required: bool = False,
    ) -> Any:
        if required and not value:
            raise self._invalid_metadata(f"{self.raw_name!r} is a required field")
        try:
            return convert(value)
        except errors as exc:
            raise self._invalid_metadata(
                f"{value!r} is invalid for {self.raw_name!r}", cause=exc
            ) from exc

    def _process_metadata_version(self, value: str) -> _MetadataVersion:
        if value not in _VALID_METADATA_VERSIONS:
            raise self._invalid_metadata(f"{value!r} is not a valid metadata version")
        return cast("_MetadataVersion", value)

    def _process_name(self, value: str) -> str:
        self._convert(
            value,
            lambda name: utils.canonicalize_name(name, validate=True),
            utils.InvalidName,
            required=True,
        )
        return value

    def _process_version(self, value: str) -> Version:
        return self._convert(
            value, version_module.parse, version_module.InvalidVersion, required=True
        )

    def _process_summary(self, value: str) -> str:
        if _LINE_BOUNDARY_RE.search(value):
            raise self._invalid_metadata(f"{self.raw_name!r} must be a single line")
        return value

    def _process_description_content_type(self, value: str) -> str:
        content_types = ["text/plain", "text/x-rst", "text/markdown"]
        invalid = f"{value!r} is not a valid content type for {self.raw_name!r}"
        message = email.message.EmailMessage()
        try:
            message["content-type"] = value
        except (ValueError, IndexError) as exc:
            raise self._invalid_metadata(invalid, cause=exc) from exc
        header = message["content-type"]
        if header.defects:
            defect = header.defects[0]
            raise self._invalid_metadata(f"{invalid}: {defect}", cause=defect)

        content_type = message.get_content_type().lower()
        if content_type not in content_types or content_type not in value.lower():
            raise self._invalid_metadata(
                f"{self.raw_name!r} must be one of {content_types}, not {value!r}"
            )
        charset = header.params.get("charset", "UTF-8")
        if charset.lower() != "utf-8":
            raise self._invalid_metadata(
                f"{self.raw_name!r} can only specify the UTF-8 charset, not {charset!r}"
            )
        markdown_variants = ["GFM", "CommonMark"]
        variant = header.params.get("variant", "GFM")
        if content_type == "text/markdown" and variant not in markdown_variants:
            raise self._invalid_metadata(
                f"valid Markdown variants for {self.raw_name!r} are "
                f"{markdown_variants}, not {variant!r}",
            )
        return value

    def _process_dynamic(self, value: list[str]) -> list[str]:
        dynamic_fields = [field.lower() for field in value]
        for field in dynamic_fields:
            if field in {"name", "version", "metadata-version"}:
                raise self._invalid_metadata(
                    f"{field!r} is not allowed as a dynamic field"
                )
            if field not in _EMAIL_TO_RAW_MAPPING:
                raise self._invalid_metadata(f"{field!r} is not a valid dynamic field")
        return dynamic_fields

    def _process_provides_extra(self, value: list[str]) -> list[utils.NormalizedName]:
        return [
            self._convert(
                name,
                lambda name: utils.canonicalize_name(name, validate=True),
                utils.InvalidName,
            )
            for name in value
        ]

    def _process_requires_python(self, value: str) -> specifiers.SpecifierSet:
        return self._convert(
            value, specifiers.SpecifierSet, specifiers.InvalidSpecifier
        )

    def _process_requires_dist(self, value: list[str]) -> list[requirements.Requirement]:
        return [
            self._convert(
                req, requirements.Requirement, requirements.InvalidRequirement
            )
            for req in value
        ]

    def _process_license_expression(self, value: str) -> NormalizedLicenseExpression:
        return self._convert(
            value, licenses.canonicalize_license_expression, ValueError
        )

    def _process_license_files(self, value: list[str]) -> list[str]:
        for path in value:
            windows = pathlib.PureWindowsPath(path)
            if ".." in path:
                problem = "parent directory indicators are not allowed"
            elif "*" in path:
                problem = "paths must be resolved"
            elif (
                pathlib.PurePosixPath(path).is_absolute()
                or windows.is_absolute()
                or windows.drive
            ):
                problem = "paths must be relative"
            elif windows.as_posix() != path:
                problem = "paths must use '/' delimiter"
            else:
                continue
            raise self._invalid_metadata(
                f"{path!r} is invalid for {self.raw_name!r}, {problem}"
            )
        return list(value)

    def _process_import_names(self, value: list[str]) -> list[str]:
        for import_name in value:
            name, semicolon, private = import_name.partition(";")
            name = name.rstrip()
            for identifier in name.split("."):
                if not identifier.isidentifier():
                    problem = "is not a valid identifier"
                elif keyword.iskeyword(identifier):
                    problem = "is a keyword"
                else:
                    continue
                raise self._invalid_metadata(
                    f"{name!r} is invalid for {self.raw_name!r}; "
                    f"{identifier!r} {problem}"
                )
            if semicolon and private.lstrip() != "private":
                raise self._invalid_metadata(
                    f"{import_name!r} is invalid for {self.raw_name!r}; "
                    "the only valid option is 'private'"
                )
        return value

    _process_import_namespaces = _process_import_names


_Str = _Validator[str | None]
_StrList = _Validator[list[str] | None]


class Metadata:
    _raw: RawMetadata

    @classmethod
    def from_raw(cls, data: RawMetadata, *, validate: bool = True) -> Metadata:
        """Without ``validate`` a field is checked when it is first read."""
        ins = cls()
        ins._raw = data.copy()
        if not validate:
            return ins

        errors: list[Exception] = []
        versions = _VALID_METADATA_VERSIONS
        metadata_version = None
        try:
            metadata_version = ins.metadata_version
        except InvalidMetadata as exc:
            errors.append(exc)

        for key in (frozenset(ins._raw) | _REQUIRED_ATTRS) - {"metadata_version"}:
            try:
                if metadata_version:
                    try:
                        added = Metadata.__dict__[key].added
                    except KeyError:
                        raise InvalidMetadata(
                            key, f"unrecognized field: {key!r}"
                        ) from None
                    if versions.index(added) > versions.index(metadata_version):
                        field = _RAW_TO_EMAIL_MAPPING[key]
                        raise InvalidMetadata(
                            field,
                            f"{field} introduced in metadata version "
                            f"{added}, not {metadata_version}",
                        )
                getattr(ins, key)
            except InvalidMetadata as exc:
                errors.append(exc)

        if errors:
            raise ExceptionGroup("invalid metadata", errors)
        return ins

    @classmethod
    def from_email(cls, data: bytes | str, *, validate: bool = True) -> Metadata:
        raw, unparsed = parse_email(data)
        if validate:
            errors: list[Exception] = [
                InvalidMetadata(
                    key,
                    f"{key!r} has invalid data"
                    if key in _EMAIL_TO_RAW_MAPPING
                    else f"unrecognized field: {key!r}",
                )
                for key in unparsed
            ]
            try:
                validated = cls.from_raw(raw, validate=validate)
            except ExceptionGroup as group:
                # An unparsed field is reported once: not again as missing.
                errors += [
                    exc
                    for exc in group.exceptions
                    if not (
                        isinstance(exc, InvalidMetadata)
                        and exc.field in unparsed
                        and _EMAIL_TO_RAW_MAPPING.get(exc.field) not in raw
                    )
                ]
            else:
                if not errors:
                    return validated
            if errors:
                raise ExceptionGroup("invalid or unparsed metadata", errors)
        return cls.from_raw(raw, validate=validate)

    # as_rfc822 writes the headers in this order.
    metadata_version: _Validator[_MetadataVersion] = _Validator()
    name: _Validator[str] = _Validator()
    version: _Validator[Version] = _Validator()
    dynamic: _StrList = _Validator(added="2.2")
    platforms: _StrList = _Validator()
    supported_platforms: _StrList = _Validator(added="1.1")
    summary: _Str = _Validator()
    description: _Str = _Validator()
    description_content_type: _Str = _Validator(added="2.1")
    keywords: _StrList = _Validator()
    home_page: _Str = _Validator()
    download_url: _Str = _Validator(added="1.1")
    author: _Str = _Validator()
    author_email: _Str = _Validator()
    maintainer: _Str = _Validator(added="1.2")
    maintainer_email: _Str = _Validator(added="1.2")
    license: _Str = _Validator()
    license_expression: _Validator[NormalizedLicenseExpression | None] = _Validator(
        added="2.4"
    )
    license_files: _StrList = _Validator(added="2.4")
    classifiers: _StrList = _Validator(added="1.1")
    requires_dist: _Validator[list[requirements.Requirement] | None] = _Validator(
        added="1.2"
    )
    requires_python: _Validator[specifiers.SpecifierSet | None] = _Validator(
        added="1.2"
    )
    requires_external: _StrList = _Validator(added="1.2")
    project_urls: _Validator[dict[str, str] | None] = _Validator(added="1.2")
    provides_extra: _Validator[list[utils.NormalizedName] | None] = _Validator(
        added="2.1"
    )
    provides_dist: _StrList = _Validator(added="1.2")
    obsoletes_dist: _StrList = _Validator(added="1.2")
    import_names: _StrList = _Validator(added="2.5")
    import_namespaces: _StrList = _Validator(added="2.5")
    requires: _StrList = _Validator(added="1.1")
    provides: _StrList = _Validator(added="1.1")
    obsoletes: _StrList = _Validator(added="1.1")

    def as_rfc822(self) -> RFC822Message:
        message = RFC822Message()
        self._write_metadata(message)
        return message

    def _write_metadata(self, message: RFC822Message) -> None:
        for name, validator in Metadata.__dict__.items():
            if not isinstance(validator, _Validator) or name == "description":
                continue
            value = getattr(self, name)
            if value is None:
                continue
            if name == "project_urls":
                value = [f"{label}, {url}" for label, url in value.items()]
            elif name == "keywords":
                value = ",".join(value)
            elif name == "import_names" and value == []:
                value = ""
            for item in value if isinstance(value, list) else [value]:
                message[validator.raw_name] = str(item)

        if self.description is not None:
            message.set_payload(self.description)
