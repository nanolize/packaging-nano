from __future__ import annotations

__lazy_modules__ = {
    "collections.abc",
    "datetime",
    "urllib.parse",
    f"{__spec__.parent}.markers",
    f"{__spec__.parent}.specifiers",
    f"{__spec__.parent}.tags",
    f"{__spec__.parent}.utils",
    f"{__spec__.parent}.version",
}

import dataclasses
import logging
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any, ClassVar
from urllib.parse import unquote, urlparse

from .markers import (
    Environment,
    Marker,
    _pep440_python_full_version,
    default_environment,
    prepare_environment,
)
from .specifiers import SpecifierSet
from .tags import create_compatible_tags_selector, sys_tags
from .utils import (
    NormalizedName,
    canonicalize_name,
    is_normalized_name,
    parse_sdist_filename,
    parse_wheel_filename,
)
from .version import Version

if TYPE_CHECKING:  # pragma: no cover
    from collections.abc import Collection, Iterator
    from pathlib import Path

    from typing_extensions import Self

    from .tags import Tag

_logger = logging.getLogger(__name__)

__all__ = [
    "Package",
    "PackageArchive",
    "PackageDirectory",
    "PackageSdist",
    "PackageVcs",
    "PackageWheel",
    "Pylock",
    "PylockSelectError",
    "PylockUnsupportedVersionError",
    "PylockValidationError",
    "is_valid_pylock_path",
]


def __dir__() -> list[str]:
    return __all__


def is_valid_pylock_path(path: Path) -> bool:
    return path.name == "pylock.toml" or bool(
        re.fullmatch(r"pylock\.([^.]+)\.toml", path.name)
    )


class PylockValidationError(Exception):
    context: str | None = None
    message: str

    def __init__(self, cause: str | Exception, *, context: str | None = None) -> None:
        self.message = str(cause)
        if isinstance(cause, PylockValidationError):
            self.message = cause.message
            if cause.context:
                context = f"{context}.{cause.context}" if context else cause.context
        self.context = context

    def __str__(self) -> str:
        if self.context:
            return f"{self.message} in {self.context!r}"
        return self.message


class PylockUnsupportedVersionError(PylockValidationError):
    pass


class PylockSelectError(Exception):
    pass


def _unexpected_type(value: object, expected: str, context: str) -> PylockValidationError:
    return PylockValidationError(
        f"Unexpected type {type(value).__name__} (expected {expected})",
        context=context,
    )


def _get(
    d: Mapping[str, Any],
    expected_type: type,
    key: str,
    convert: Callable[[Any], Any] | None = None,
    *,
    required: bool = False,
) -> Any:
    value = d.get(key)
    if value is not None:
        if not isinstance(value, expected_type) or (
            expected_type is int and isinstance(value, bool)
        ):
            raise _unexpected_type(value, expected_type.__name__, key)
        if convert is not None:
            try:
                value = convert(value)
            except Exception as e:
                raise PylockValidationError(e, context=key) from e
    if value is None and required:
        raise PylockValidationError("Missing required value", context=key)
    return value


def _get_sequence(
    d: Mapping[str, Any],
    item_type: type,
    key: str,
    convert: Callable[[Any], Any] | None = None,
    *,
    required: bool = False,
) -> Any:
    """``item_type`` and ``convert`` apply to each item."""
    value = _get(d, Sequence, key, required=required)
    if value is None:
        return None
    if isinstance(value, (str, bytes)):
        raise _unexpected_type(value, "Sequence", key)
    for i, item in enumerate(value):
        if not isinstance(item, item_type):
            raise _unexpected_type(item, item_type.__name__, f"{key}[{i}]")
    if convert is None:
        return value
    result: list[Any] = []
    try:
        for item in value:
            result.append(convert(item))
    except Exception as e:
        raise PylockValidationError(e, context=f"{key}[{len(result)}]") from e
    return result


def _validate_normalized_name(name: str) -> NormalizedName:
    if not is_normalized_name(name):
        raise PylockValidationError(f"Name {name!r} is not normalized")
    return NormalizedName(name)


def _validate_path_url(source: Any) -> Any:
    if not source.path and not source.url:
        raise PylockValidationError("path or url must be provided")
    return source


def _validate_hashes(hashes: Mapping[str, Any]) -> Mapping[str, Any]:
    if not hashes:
        raise PylockValidationError("At least one hash must be provided")
    if not all(isinstance(value, str) for value in hashes.values()):
        raise PylockValidationError("Hash values must be strings")
    return hashes


@dataclass(frozen=True, kw_only=True, slots=True)
class PackageVcs:
    type: str
    url: str | None = None
    path: str | None = None
    requested_revision: str | None = None
    commit_id: str
    subdirectory: str | None = None

    @classmethod
    def _from_dict(cls, d: Mapping[str, Any]) -> Self:
        return _validate_path_url(
            cls(
                type=_get(d, str, "type", required=True),
                url=_get(d, str, "url"),
                path=_get(d, str, "path"),
                requested_revision=_get(d, str, "requested-revision"),
                commit_id=_get(d, str, "commit-id", required=True),
                subdirectory=_get(d, str, "subdirectory"),
            )
        )


@dataclass(frozen=True, kw_only=True, slots=True)
class PackageDirectory:
    path: str
    editable: bool | None = None
    subdirectory: str | None = None

    @classmethod
    def _from_dict(cls, d: Mapping[str, Any]) -> Self:
        return cls(
            path=_get(d, str, "path", required=True),
            editable=_get(d, bool, "editable"),
            subdirectory=_get(d, str, "subdirectory"),
        )


@dataclass(frozen=True, kw_only=True, slots=True)
class PackageArchive:
    url: str | None = None
    path: str | None = None
    size: int | None = None
    upload_time: datetime | None = None
    hashes: Mapping[str, str]
    subdirectory: str | None = None

    @classmethod
    def _from_dict(cls, d: Mapping[str, Any]) -> Self:
        return _validate_path_url(
            cls(
                url=_get(d, str, "url"),
                path=_get(d, str, "path"),
                size=_get(d, int, "size"),
                upload_time=_get(d, datetime, "upload-time"),
                hashes=_get(d, Mapping, "hashes", _validate_hashes, required=True),
                subdirectory=_get(d, str, "subdirectory"),
            )
        )


@dataclass(frozen=True, kw_only=True, slots=True)
class _PackageFile:
    _kind: ClassVar[str]

    name: str | None = None
    upload_time: datetime | None = None
    url: str | None = None
    path: str | None = None
    size: int | None = None
    hashes: Mapping[str, str]

    @classmethod
    def _from_dict(cls, d: Mapping[str, Any]) -> Self:
        return _validate_path_url(
            cls(
                name=_get(d, str, "name"),
                upload_time=_get(d, datetime, "upload-time"),
                url=_get(d, str, "url"),
                path=_get(d, str, "path"),
                size=_get(d, int, "size"),
                hashes=_get(d, Mapping, "hashes", _validate_hashes, required=True),
            )
        )

    @property
    def filename(self) -> str:
        filename = self.name
        if not filename and self.path:
            filename = self.path.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
        if not filename and self.url:
            filename = unquote(urlparse(self.url).path.rsplit("/", 1)[-1])
        if not filename:
            raise PylockValidationError(f"Cannot determine {self._kind} filename")
        return filename


@dataclass(frozen=True, kw_only=True, slots=True)
class PackageSdist(_PackageFile):
    _kind = "sdist"


@dataclass(frozen=True, kw_only=True, slots=True)
class PackageWheel(_PackageFile):
    _kind = "wheel"


@dataclass(frozen=True, kw_only=True, slots=True)
class Package:
    name: NormalizedName
    version: Version | None = None
    marker: Marker | None = None
    requires_python: SpecifierSet | None = None
    dependencies: Sequence[Mapping[str, Any]] | None = None
    vcs: PackageVcs | None = None
    directory: PackageDirectory | None = None
    archive: PackageArchive | None = None
    index: str | None = None
    sdist: PackageSdist | None = None
    wheels: Sequence[PackageWheel] | None = None
    attestation_identities: Sequence[Mapping[str, Any]] | None = None
    tool: Mapping[str, Any] | None = None

    @classmethod
    def _from_dict(cls, d: Mapping[str, Any]) -> Self:
        package = cls(
            name=_get(d, str, "name", _validate_normalized_name, required=True),
            version=_get(d, str, "version", Version),
            requires_python=_get(d, str, "requires-python", SpecifierSet),
            dependencies=_get_sequence(d, Mapping, "dependencies"),
            marker=_get(d, str, "marker", Marker),
            vcs=_get(d, Mapping, "vcs", PackageVcs._from_dict),
            directory=_get(d, Mapping, "directory", PackageDirectory._from_dict),
            archive=_get(d, Mapping, "archive", PackageArchive._from_dict),
            index=_get(d, str, "index"),
            sdist=_get(d, Mapping, "sdist", PackageSdist._from_dict),
            wheels=_get_sequence(d, Mapping, "wheels", PackageWheel._from_dict),
            attestation_identities=_get_sequence(d, Mapping, "attestation-identities"),
            tool=_get(d, Mapping, "tool"),
        )
        direct = bool(package.vcs) + bool(package.directory) + bool(package.archive)
        if not package.is_direct:
            if direct:
                raise PylockValidationError(
                    "None of vcs, directory, archive must be set "
                    "if sdist or wheels are set"
                )
        elif direct != 1:
            raise PylockValidationError(
                "Exactly one of vcs, directory, archive must be set "
                "if sdist and wheels are not set"
            )
        for i, wheel in enumerate(package.wheels or []):
            package._check_file(wheel, parse_wheel_filename, f"wheels[{i}]")
        if package.sdist:
            package._check_file(package.sdist, parse_sdist_filename, "sdist")
        for i, identity in enumerate(package.attestation_identities or []):
            try:
                _get(identity, str, "kind", required=True)
            except Exception as e:
                raise PylockValidationError(
                    e, context=f"attestation-identities[{i}]"
                ) from e
        return package

    def _check_file(
        self, file: _PackageFile, parse: Callable[[str], tuple[Any, ...]], context: str
    ) -> None:
        filename = file.filename
        try:
            name, version = parse(filename)[:2]
        except Exception as e:
            raise PylockValidationError(
                f"Invalid {file._kind} filename {filename!r}", context=context
            ) from e
        if name != self.name:
            raise PylockValidationError(
                f"Name in {filename!r} is not consistent with "
                f"package name {self.name!r}",
                context=context,
            )
        if self.version and version != self.version:
            raise PylockValidationError(
                f"Version in {filename!r} is not consistent with "
                f"package version {str(self.version)!r}",
                context=context,
            )

    @property
    def is_direct(self) -> bool:
        return not (self.sdist or self.wheels)


@dataclass(frozen=True, kw_only=True, slots=True)
class Pylock:
    lock_version: Version
    environments: Sequence[Marker] | None = None
    requires_python: SpecifierSet | None = None
    extras: Sequence[NormalizedName] | None = None
    dependency_groups: Sequence[str] | None = None
    default_groups: Sequence[str] | None = None
    created_by: str
    packages: Sequence[Package]
    tool: Mapping[str, Any] | None = None

    @classmethod
    def _from_dict(cls, d: Mapping[str, Any]) -> Self:
        pylock = cls(
            lock_version=_get(d, str, "lock-version", Version, required=True),
            environments=_get_sequence(d, str, "environments", Marker),
            extras=_get_sequence(d, str, "extras", _validate_normalized_name),
            dependency_groups=_get_sequence(d, str, "dependency-groups"),
            default_groups=_get_sequence(d, str, "default-groups"),
            created_by=_get(d, str, "created-by", required=True),
            requires_python=_get(d, str, "requires-python", SpecifierSet),
            packages=_get_sequence(
                d, Mapping, "packages", Package._from_dict, required=True
            ),
            tool=_get(d, Mapping, "tool"),
        )
        if not Version("1") <= pylock.lock_version < Version("2"):
            raise PylockUnsupportedVersionError(
                f"pylock version {pylock.lock_version} is not supported"
            )
        if pylock.lock_version > Version("1.0"):
            _logger.warning(
                "pylock minor version %s is not supported", pylock.lock_version
            )
        return pylock

    @classmethod
    def from_dict(cls, d: Mapping[str, Any], /) -> Self:
        return cls._from_dict(d)

    def to_dict(self) -> Mapping[str, Any]:
        def toml_table(items: list[tuple[str, Any]]) -> dict[str, Any]:
            table = {}
            for key, value in items:
                if isinstance(value, (Version, Marker, SpecifierSet)):
                    value = str(value)
                elif key == "environments" and isinstance(value, Sequence):
                    value = [str(v) for v in value]
                if value is not None:
                    table[key.replace("_", "-")] = value
            return table

        return dataclasses.asdict(self, dict_factory=toml_table)

    def validate(self) -> None:
        self.from_dict(self.to_dict())

    def select(
        self,
        *,
        environment: Environment | None = None,
        tags: Sequence[Tag] | None = None,
        extras: Collection[str] | None = None,
        dependency_groups: Collection[str] | None = None,
        prefer_sdist_predicate: Callable[[NormalizedName], bool] | None = None,
    ) -> Iterator[
        tuple[
            Package,
            PackageVcs
            | PackageDirectory
            | PackageArchive
            | PackageWheel
            | PackageSdist,
        ]
    ]:
        """``environment`` and ``tags`` default to the running interpreter's and
        ``dependency_groups`` to the lock file's default groups. Only for a
        valid lock file."""
        selected_extras = {canonicalize_name(extra) for extra in extras or ()}
        unknown = selected_extras - set(self.extras or ())
        if unknown:
            raise PylockSelectError(f"Undeclared extras: {', '.join(sorted(unknown))}")

        default_groups = self.default_groups or []
        selected_groups = {canonicalize_name(g) for g in dependency_groups or ()}
        unknown = selected_groups - {
            canonicalize_name(g) for g in [*(self.dependency_groups or ()), *default_groups]
        }
        if unknown:
            raise PylockSelectError(
                f"Undeclared dependency groups: {', '.join(sorted(unknown))}"
            )

        select_wheels = create_compatible_tags_selector(
            tags if tags is not None else sys_tags()
        )
        overrides: dict[str, Any] = dict(
            environment or {},
            extras=frozenset(selected_extras),
            # an empty collection selects no group at all
            dependency_groups=frozenset(
                default_groups if dependency_groups is None else selected_groups
            ),
        )
        python_full_version = _pep440_python_full_version(
            (environment or default_environment())["python_full_version"]
        )
        unsatisfied = (
            f"python_full_version {python_full_version!r} in provided environment "
            "does not satisfy the Python version requirement"
        )

        if self.requires_python and not self.requires_python.contains(
            python_full_version
        ):
            raise PylockSelectError(f"{unsatisfied} {str(self.requires_python)!r}")

        if self.environments is not None:
            # prepared only once a marker needs it: an empty list builds none
            requirement_env = None
            for env_marker in self.environments:
                requirement_env = requirement_env or prepare_environment(
                    environment or {},  # type: ignore[arg-type]
                    context="requirement",
                )
                if env_marker.evaluate_prepared(requirement_env):
                    break
            else:
                raise PylockSelectError(
                    "Provided environment does not satisfy any of the "
                    "environments specified in the lock file"
                )

        lock_file_env = None
        selected: dict[str, tuple[int, Package]] = {}
        for index, package in enumerate(self.packages):
            if package.marker:
                lock_file_env = lock_file_env or prepare_environment(
                    overrides, context="lock_file"
                )
                if not package.marker.evaluate_prepared(lock_file_env):
                    continue
            if package.requires_python and not package.requires_python.contains(
                python_full_version
            ):
                raise PylockSelectError(
                    f"{unsatisfied} {str(package.requires_python)!r} for package "
                    f"{package.name!r} at packages[{index}]"
                )
            if package.name in selected:
                raise PylockSelectError(
                    f"Multiple packages with the name {package.name!r} are "
                    f"selected at packages[{index}] and "
                    f"packages[{selected[package.name][0]}]"
                )
            selected[package.name] = (index, package)

        for index, package in selected.values():
            direct = package.vcs or package.directory or package.archive
            if direct is not None:
                yield package, direct
                continue
            sdist = package.sdist
            prefer_sdist = (
                sdist is not None
                and prefer_sdist_predicate is not None
                and prefer_sdist_predicate(package.name)
            )
            wheel = None
            if package.wheels and not prefer_sdist:
                wheel = next(
                    select_wheels(
                        (candidate, parse_wheel_filename(candidate.filename)[-1])
                        for candidate in package.wheels
                    ),
                    None,
                )
                if not wheel and sdist is None:
                    raise PylockSelectError(
                        f"No wheel found matching the provided tags "
                        f"for package {package.name!r} "
                        f"at packages[{index}], "
                        f"and no sdist available as a fallback"
                    )
            if wheel:
                yield package, wheel
            elif sdist is not None:
                yield package, sdist
            else:
                raise NotImplementedError  # pragma: no cover
