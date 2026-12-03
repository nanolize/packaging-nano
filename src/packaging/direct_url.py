from __future__ import annotations

__lazy_modules__ = {"collections.abc", "urllib.parse"}

import dataclasses
import re
import urllib.parse
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, TypeVar

if TYPE_CHECKING:  # pragma: no cover
    import sys
    from collections.abc import Collection

    if sys.version_info >= (3, 11):
        from typing import Self
    else:
        from typing_extensions import Self

__all__ = [
    "ArchiveInfo",
    "DirInfo",
    "DirectUrl",
    "DirectUrlValidationError",
    "VcsInfo",
]


def __dir__() -> list[str]:
    return __all__


_T = TypeVar("_T")


def _get(
    d: Mapping[str, Any], expected_type: type[_T], key: str, required: bool = False
) -> _T | None:
    value = d.get(key)
    if value is None:
        if required:
            raise DirectUrlValidationError("Missing required value", context=key)
    elif not isinstance(value, expected_type):
        raise DirectUrlValidationError(
            f"Unexpected type {type(value).__name__} "
            f"(expected {expected_type.__name__})",
            context=key,
        )
    return value


def _get_object(d: Mapping[str, Any], target_type: type[_T], key: str) -> _T | None:
    value = _get(d, Mapping, key)
    if value is None:
        return None
    try:
        return target_type._from_dict(value)  # type: ignore[attr-defined]
    except Exception as e:
        raise DirectUrlValidationError(e, context=key) from e


_PEP610_USER_PASS_ENV_VARS_REGEX = re.compile(
    r"^\$\{[A-Za-z0-9-_]+\}(:\$\{[A-Za-z0-9-_]+\})?$"
)


def _strip_url(url: str, safe_user_passwords: Collection[str]) -> str:
    """Drop ``user:password@`` unless it is a safe value or only names environment variables."""
    parts = urllib.parse.urlsplit(url)
    credentials, at, host = parts.netloc.rpartition("@")
    if (
        at
        and credentials not in safe_user_passwords
        and not _PEP610_USER_PASS_ENV_VARS_REGEX.match(credentials)
    ):
        parts = parts._replace(netloc=host)
    return urllib.parse.urlunsplit(parts)


class DirectUrlValidationError(Exception):
    # dotted path of the keys that lead to the bad value
    context: str | None = None
    message: str

    def __init__(
        self,
        cause: str | Exception,
        *,
        context: str | None = None,
    ) -> None:
        if isinstance(cause, DirectUrlValidationError):
            inner = cause.context
            self.context = f"{context}.{inner}" if context and inner else inner or context
            self.message = cause.message
        else:
            self.context = context
            self.message = str(cause)

    def __str__(self) -> str:
        if self.context:
            return f"{self.message} in {self.context!r}"
        return self.message


@dataclasses.dataclass(frozen=True, kw_only=True, slots=True)
class VcsInfo:
    vcs: str
    commit_id: str
    requested_revision: str | None = None

    @classmethod
    def _from_dict(cls, d: Mapping[str, Any]) -> Self:
        return cls(
            vcs=_get(d, str, "vcs", True),
            requested_revision=_get(d, str, "requested_revision"),
            commit_id=_get(d, str, "commit_id", True),
        )


@dataclasses.dataclass(frozen=True, kw_only=True, slots=True)
class ArchiveInfo:
    hashes: Mapping[str, str] | None = None

    @classmethod
    def _from_dict(cls, d: Mapping[str, Any]) -> Self:
        hashes = _get(d, Mapping, "hashes")
        if hashes is not None and not all(
            isinstance(h, str) for h in hashes.values()
        ):
            raise DirectUrlValidationError(
                "Hash values must be strings", context="hashes"
            )
        # the pre-PEP 710 "hash": "<algorithm>=<hash>" has to agree with "hashes"
        legacy_hash = _get(d, str, "hash")
        if legacy_hash is not None:
            algorithm, eq, value = legacy_hash.partition("=")
            if not eq:
                raise DirectUrlValidationError(
                    "Invalid hash format (expected '<algorithm>=<hash>')",
                    context="hash",
                )
            if hashes is None:
                hashes = {algorithm: value}
            elif algorithm not in hashes:
                raise DirectUrlValidationError(
                    f"Algorithm {algorithm!r} used in hash field "
                    "is not present in hashes field",
                    context="hashes",
                )
            elif hashes[algorithm] != value:
                raise DirectUrlValidationError(
                    f"Algorithm {algorithm!r} used in hash field "
                    "has different value in hashes field",
                    context="hash",
                )
        return cls(hashes=hashes)


@dataclasses.dataclass(frozen=True, kw_only=True, slots=True)
class DirInfo:
    editable: bool | None = None

    @classmethod
    def _from_dict(cls, d: Mapping[str, Any]) -> Self:
        return cls(editable=_get(d, bool, "editable"))


@dataclasses.dataclass(frozen=True, kw_only=True, slots=True)
class DirectUrl:
    url: str
    archive_info: ArchiveInfo | None = None
    vcs_info: VcsInfo | None = None
    dir_info: DirInfo | None = None
    subdirectory: str | None = None

    @classmethod
    def _from_dict(cls, d: Mapping[str, Any]) -> Self:
        self = cls(
            url=_get(d, str, "url", True),
            archive_info=_get_object(d, ArchiveInfo, "archive_info"),
            vcs_info=_get_object(d, VcsInfo, "vcs_info"),
            dir_info=_get_object(d, DirInfo, "dir_info"),
            subdirectory=_get(d, str, "subdirectory"),
        )
        if bool(self.vcs_info) + bool(self.archive_info) + bool(self.dir_info) != 1:
            raise DirectUrlValidationError(
                "Exactly one of vcs_info, archive_info, dir_info must be present"
            )
        if self.dir_info is not None:
            parts = urllib.parse.urlsplit(self.url)
            if parts.scheme != "file":
                raise DirectUrlValidationError(
                    "URL scheme must be file:// when dir_info is present",
                    context="url",
                )
            if not parts.path.startswith("/"):
                raise DirectUrlValidationError(
                    "File URL must be absolute when dir_info is present",
                    context="url",
                )
        return self

    @classmethod
    def from_dict(cls, d: Mapping[str, Any], /) -> Self:
        return cls._from_dict(d)

    def to_dict(
        self,
        *,
        generate_legacy_hash: bool = False,
        strip_user_password: bool = True,
        safe_user_passwords: Collection[str] = ("git",),
    ) -> Mapping[str, Any]:
        """JSON-ready mapping without None values; the legacy hash is the first of hashes."""
        res = dataclasses.asdict(
            self, dict_factory=lambda items: {k: v for k, v in items if v is not None}
        )
        if generate_legacy_hash and self.archive_info and self.archive_info.hashes:
            res["archive_info"]["hash"] = "=".join(
                next(iter(self.archive_info.hashes.items()))
            )
        if strip_user_password:
            res["url"] = _strip_url(self.url, safe_user_passwords)
        return res

    def validate(self) -> None:
        self.from_dict(self.to_dict())
