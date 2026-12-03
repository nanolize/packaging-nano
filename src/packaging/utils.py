# This file is dual licensed under the terms of the Apache License, Version
# 2.0, and the BSD License. See the LICENSE file in the root of this repository
# for complete details.

from __future__ import annotations

__lazy_modules__ = {f"{__spec__.parent}.tags", f"{__spec__.parent}.version"}

import re
from typing import NewType, cast

from .tags import InvalidTag, Tag, UnsortedTagsError, parse_tag
from .version import InvalidVersion, Version, _TrimmedRelease

__all__ = [
    "BuildTag",
    "InvalidName",
    "InvalidSdistFilename",
    "InvalidWheelFilename",
    "NormalizedName",
    "canonicalize_name",
    "canonicalize_version",
    "is_normalized_name",
    "parse_sdist_filename",
    "parse_wheel_filename",
]


def __dir__() -> list[str]:
    return __all__


# () or (build number, rest of the build tag)
BuildTag = tuple[()] | tuple[int, str]
NormalizedName = NewType("NormalizedName", str)


class InvalidName(ValueError):
    pass


class InvalidWheelFilename(ValueError):
    pass


class InvalidSdistFilename(ValueError):
    pass


_validate_regex = re.compile(
    r"[a-z0-9]|[a-z0-9][a-z0-9._-]*[a-z0-9]", re.IGNORECASE | re.ASCII
)
_normalized_regex = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*", re.ASCII)
_build_tag_regex = re.compile(r"(\d+)(.*)\Z", re.ASCII)
_wheel_name_regex = re.compile(r"^[\w._]+\Z", re.UNICODE)


def canonicalize_name(name: str, *, validate: bool = False) -> NormalizedName:
    if validate and not _validate_regex.fullmatch(name):
        raise InvalidName(f"name is invalid: {name!r}")
    # str.replace is much faster here than a regular expression
    value = name.lower().replace("_", "-").replace(".", "-")
    while "--" in value:
        value = value.replace("--", "-")
    return cast("NormalizedName", value)


def is_normalized_name(name: str) -> bool:
    return _normalized_regex.fullmatch(name) is not None


def canonicalize_version(
    version: Version | str, *, strip_trailing_zero: bool = True
) -> str:
    """A string that is not a valid version comes back unchanged."""
    if isinstance(version, str):
        try:
            version = Version(version)
        except InvalidVersion:
            return str(version)
    return str(_TrimmedRelease(version) if strip_trailing_zero else version)


def parse_wheel_filename(
    filename: str,
    *,
    validate_order: bool = False,
) -> tuple[NormalizedName, Version, BuildTag, frozenset[Tag]]:
    def invalid(reason: str) -> InvalidWheelFilename:
        return InvalidWheelFilename(f"{reason}: {filename!r}")

    if not filename.endswith(".whl"):
        raise invalid("Invalid wheel filename (extension must be '.whl')")
    filename = filename[:-4]
    dashes = filename.count("-")
    if dashes not in (4, 5):
        raise invalid("Invalid wheel filename (wrong number of parts)")
    # the tag keeps its two dashes: name-version[-build]-python-abi-platform
    name_part, version_part, *build_part, tag_part = filename.split("-", dashes - 2)
    # PEP 427 escapes runs of other characters to "_", so "__" cannot occur.
    if "__" in name_part or not _wheel_name_regex.match(name_part):
        raise invalid("Invalid project name")
    try:
        version = Version(version_part)
    except InvalidVersion as e:
        raise invalid("Invalid wheel filename (invalid version)") from e
    build: BuildTag = ()
    if build_part:
        build_match = _build_tag_regex.match(build_part[0])
        if build_match is None:
            raise InvalidWheelFilename(
                f"Invalid build number: {build_part[0]} in {filename!r}"
            )
        build = (int(build_match.group(1)), build_match.group(2))
    try:
        tags = parse_tag(tag_part, validate_order=validate_order)
    except UnsortedTagsError:
        raise invalid(
            "Invalid wheel filename (compressed tag set components must be in "
            "sorted order per PEP 425)"
        ) from None
    except InvalidTag:
        raise invalid("Invalid wheel filename (invalid tag component)") from None
    return canonicalize_name(name_part), version, build, tags


def parse_sdist_filename(filename: str) -> tuple[NormalizedName, Version]:
    def invalid(reason: str) -> InvalidSdistFilename:
        return InvalidSdistFilename(f"Invalid sdist filename{reason}: {filename!r}")

    stem = filename.removesuffix(".tar.gz")
    if stem == filename:
        stem = filename.removesuffix(".zip")
    if stem == filename:
        raise invalid(" (extension must be '.tar.gz' or '.zip')")
    # The version cannot hold a dash once normalized, so the last one separates it.
    name_part, sep, version_part = stem.rpartition("-")
    if not sep:
        raise invalid("")
    if not name_part:
        raise invalid(" (empty project name)")
    try:
        version = Version(version_part)
    except InvalidVersion as e:
        raise invalid(" (invalid version)") from e
    return canonicalize_name(name_part), version
