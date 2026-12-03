# This file is dual licensed under the terms of the Apache License, Version
# 2.0, and the BSD License. See the LICENSE file in the root of this repository
# for complete details.

from __future__ import annotations

__lazy_modules__ = {"functools"}

import builtins
import re
import sys
import typing
from collections.abc import Callable
from typing import Any, Literal, NamedTuple, SupportsInt

if typing.TYPE_CHECKING:
    from typing_extensions import Self

if sys.version_info >= (3, 13):  # pragma: no cover
    from warnings import deprecated as _deprecated
elif typing.TYPE_CHECKING:
    from typing_extensions import deprecated as _deprecated
else:  # pragma: no cover
    import functools
    import warnings

    def _deprecated(message: str) -> object:
        def decorator(func: Callable[..., object]) -> object:
            @functools.wraps(func)
            def wrapper(*args: object, **kwargs: object) -> object:
                warnings.warn(message, category=DeprecationWarning, stacklevel=2)
                return func(*args, **kwargs)

            return wrapper

        return decorator


_LETTER_NORMALIZATION = {
    "alpha": "a",
    "beta": "b",
    "c": "rc",
    "pre": "rc",
    "preview": "rc",
    "rev": "post",
    "r": "post",
}

__all__ = ["VERSION_PATTERN", "InvalidVersion", "Version", "normalize_pre", "parse"]


def __dir__() -> list[str]:
    return __all__


LocalType = tuple[int | str, ...]

CmpLocalType = tuple[tuple[int, str], ...]
CmpSuffix = tuple[int, int, int, int, int, int]
CmpKey = (
    tuple[int, tuple[int, ...], CmpSuffix]
    | tuple[int, tuple[int, ...], CmpSuffix, CmpLocalType]
)
VersionComparisonMethod = Callable[[CmpKey, CmpKey], bool]

_UNSET: Any = (
    object() if sys.version_info < (3, 15) else builtins.sentinel("_UNSET")  # type: ignore[attr-defined]
)


def normalize_pre(letter: str, /) -> str:
    letter = letter.lower()
    return _LETTER_NORMALIZATION.get(letter, letter)


def parse(version: str) -> Version:
    return Version(version)


class InvalidVersion(ValueError):
    pass


class _BaseVersion:
    __slots__ = ()

    # Subclasses provide ``_key``, the tuple all comparisons and the hash go by.
    if typing.TYPE_CHECKING:

        @property
        def _key(self) -> tuple[Any, ...]: ...

    def __hash__(self) -> int:
        return hash(self._key)

    def __lt__(self, other: _BaseVersion) -> bool:
        if not isinstance(other, _BaseVersion):
            return NotImplemented
        return self._key < other._key

    def __le__(self, other: _BaseVersion) -> bool:
        if not isinstance(other, _BaseVersion):
            return NotImplemented
        return self._key <= other._key

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, _BaseVersion):
            return NotImplemented
        return self._key == other._key

    def __ge__(self, other: _BaseVersion) -> bool:
        if not isinstance(other, _BaseVersion):
            return NotImplemented
        return self._key >= other._key

    def __gt__(self, other: _BaseVersion) -> bool:
        if not isinstance(other, _BaseVersion):
            return NotImplemented
        return self._key > other._key

    def __ne__(self, other: object) -> bool:
        if not isinstance(other, _BaseVersion):
            return NotImplemented
        return self._key != other._key


# Not anchored, so it can be embedded; compile with re.VERBOSE | re.IGNORECASE.
_VERSION_PATTERN = r"""
    v?+                                                   # optional leading v
    (?a:
        (?:(?P<epoch>[0-9]+)!)?+                          # epoch
        (?P<release>[0-9]+(?:\.[0-9]+)*+)                 # release segment
        (?P<pre>                                          # pre-release
            [._-]?+
            (?P<pre_l>alpha|a|beta|b|preview|pre|c|rc)
            [._-]?+
            (?P<pre_n>[0-9]+)?
        )?+
        (?P<post>                                         # post release
            (?:-(?P<post_n1>[0-9]+))
            |
            (?:
                [._-]?
                (?P<post_l>post|rev|r)
                [._-]?
                (?P<post_n2>[0-9]+)?
            )
        )?+
        (?P<dev>                                          # dev release
            [._-]?+
            (?P<dev_l>dev)
            [._-]?+
            (?P<dev_n>[0-9]+)?
        )?+
    )
    (?a:\+
        (?P<local>                                        # local version
            [a-z0-9]+
            (?:[._-][a-z0-9]+)*+
        )
    )?+
"""

_VERSION_PATTERN_OLD = _VERSION_PATTERN.replace("*+", "*").replace("?+", "?")

# Possessive qualifiers need Python 3.11, and were buggy before these releases.
VERSION_PATTERN = (
    _VERSION_PATTERN_OLD
    if (sys.implementation.name == "cpython" and sys.version_info < (3, 11, 5))
    or (sys.implementation.name == "pypy" and sys.version_info < (3, 11, 13))
    or sys.version_info < (3, 11)
    else _VERSION_PATTERN
)

_LOCAL_PATTERN = re.compile(r"[a-z0-9]+(?:[._-][a-z0-9]+)*", re.IGNORECASE | re.ASCII)

# A string of only these characters is a plain release, parsed without the regex.
_SIMPLE_VERSION_INDICATORS = frozenset(".0123456789")


def _is_count(value: object) -> bool:
    return isinstance(value, int) and value >= 0


def _validate_epoch(value: object, /) -> int:
    epoch = value or 0
    if _is_count(epoch):
        return epoch  # type: ignore[return-value]
    raise InvalidVersion(f"epoch must be non-negative integer, got {epoch}")


def _validate_release(value: object, /) -> tuple[int, ...]:
    release = (0,) if value is None else value
    if isinstance(release, tuple) and release and all(map(_is_count, release)):
        return release
    raise InvalidVersion(
        f"release must be a non-empty tuple of non-negative integers, got {release}"
    )


def _validate_pre(value: object, /) -> tuple[Literal["a", "b", "rc"], int] | None:
    if value is None:
        return None
    if isinstance(value, tuple) and len(value) == 2:
        letter, number = value
        if (
            isinstance(letter, str)
            and (normalized := normalize_pre(letter)) in {"a", "b", "rc"}
            and _is_count(number)
        ):
            return normalized, number  # type: ignore[return-value]
    raise InvalidVersion(
        f"pre must be a tuple of ('a'|'b'|'rc', non-negative int), got {value}"
    )


def _validate_segment(name: str, value: object) -> tuple[Any, int] | None:
    if value is None:
        return None
    if _is_count(value):
        return name, value  # type: ignore[return-value]
    raise InvalidVersion(f"{name} must be non-negative integer, got {value}")


def _validate_post(value: object, /) -> tuple[Literal["post"], int] | None:
    return _validate_segment("post", value)


def _validate_dev(value: object, /) -> tuple[Literal["dev"], int] | None:
    return _validate_segment("dev", value)


def _validate_local(value: object, /) -> LocalType | None:
    if value is None:
        return None
    if isinstance(value, str) and _LOCAL_PATTERN.fullmatch(value):
        return _parse_local_version(value)
    raise InvalidVersion(f"local must be a valid version string, got {value!r}")


# What Version._version held before 26.1; old pickles carry instances of it.
class _Version(NamedTuple):
    epoch: int
    release: tuple[int, ...]
    dev: tuple[Literal["dev"], int] | None
    pre: tuple[Literal["a", "b", "rc"], int] | None
    post: tuple[Literal["post"], int] | None
    local: LocalType | None


class Version(_BaseVersion):
    __slots__ = (
        "_dev",
        "_epoch",
        "_hash_cache",
        "_key_cache",
        "_local",
        "_post",
        "_pre",
        "_release",
    )
    __match_args__ = ("_str",)

    _regex = re.compile(r"\s*" + VERSION_PATTERN + r"\s*", re.VERBOSE | re.IGNORECASE)

    _epoch: int
    _release: tuple[int, ...]
    _dev: tuple[Literal["dev"], int] | None
    _pre: tuple[Literal["a", "b", "rc"], int] | None
    _post: tuple[Literal["post"], int] | None
    _local: LocalType | None
    _hash_cache: int | None
    _key_cache: CmpKey | None

    def __init__(self, version: str) -> None:
        self._key_cache = self._hash_cache = None
        try:
            if _SIMPLE_VERSION_INDICATORS.issuperset(version):
                parts = version.split(".")
                if "" in parts:
                    raise InvalidVersion(f"Invalid version: {version!r}")
                self._release = tuple(map(int, parts))
                self._epoch = 0
                self._pre = self._post = self._dev = self._local = None
                return
            match = self._regex.fullmatch(version)
        except (TypeError, AttributeError):
            match = None
        if not match:
            raise InvalidVersion(f"Invalid version: {version!r}")
        epoch, release, pre_l, pre_n, post_n1, post_l, post_n2, dev_l, dev_n, local = (
            match.group(
                "epoch",
                "release",
                "pre_l",
                "pre_n",
                "post_n1",
                "post_l",
                "post_n2",
                "dev_l",
                "dev_n",
                "local",
            )
        )
        self._epoch = int(epoch or 0)
        self._release = tuple(map(int, release.split(".")))
        self._pre = _parse_letter_version(pre_l, pre_n)  # type: ignore[assignment]
        self._post = _parse_letter_version(post_l, post_n1 or post_n2)  # type: ignore[assignment]
        self._dev = _parse_letter_version(dev_l, dev_n)  # type: ignore[assignment]
        self._local = _parse_local_version(local)

    @classmethod
    def from_parts(
        cls,
        *,
        epoch: int = 0,
        release: tuple[int, ...],
        pre: tuple[str, int] | None = None,
        post: int | None = None,
        dev: int | None = None,
        local: str | None = None,
    ) -> Self:
        new = cls.__new__(cls)
        new.__setstate__(
            (
                _validate_epoch(epoch),
                _validate_release(release),
                _validate_pre(pre),
                _validate_post(post),
                _validate_dev(dev),
                _validate_local(local),
            )
        )
        return new

    def __replace__(
        self,
        *,
        epoch: int | None = _UNSET,
        release: tuple[int, ...] | None = _UNSET,
        pre: tuple[str, int] | None = _UNSET,
        post: int | None = _UNSET,
        dev: int | None = _UNSET,
        local: str | None = _UNSET,
    ) -> Self:
        state = self.__getstate__()
        changed = (
            state[0] if epoch is _UNSET else _validate_epoch(epoch),
            state[1] if release is _UNSET else _validate_release(release),
            state[2] if pre is _UNSET else _validate_pre(pre),
            state[3] if post is _UNSET else _validate_post(post),
            state[4] if dev is _UNSET else _validate_dev(dev),
            state[5] if local is _UNSET else _validate_local(local),
        )
        if changed == state:
            return self
        new = self.__class__.__new__(self.__class__)
        new.__setstate__(changed)
        return new

    @property
    def _key(self) -> CmpKey:
        if self._key_cache is None:
            self._key_cache = _cmpkey(*self.__getstate__())
        return self._key_cache

    def __hash__(self) -> int:
        if (cached := self._hash_cache) is None:
            self._hash_cache = cached = hash(self._key_cache or self._key)
        return cached

    # A cached key is never falsy, so ``or`` skips the property call on the hot path.
    def __lt__(self, other: _BaseVersion) -> bool:
        if isinstance(other, Version):
            return (self._key_cache or self._key) < (other._key_cache or other._key)
        return super().__lt__(other)

    def __le__(self, other: _BaseVersion) -> bool:
        if isinstance(other, Version):
            return (self._key_cache or self._key) <= (other._key_cache or other._key)
        return super().__le__(other)

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Version):
            return (self._key_cache or self._key) == (other._key_cache or other._key)
        return super().__eq__(other)

    def __ge__(self, other: _BaseVersion) -> bool:
        if isinstance(other, Version):
            return (self._key_cache or self._key) >= (other._key_cache or other._key)
        return super().__ge__(other)

    def __gt__(self, other: _BaseVersion) -> bool:
        if isinstance(other, Version):
            return (self._key_cache or self._key) > (other._key_cache or other._key)
        return super().__gt__(other)

    def __ne__(self, other: object) -> bool:
        if isinstance(other, Version):
            return (self._key_cache or self._key) != (other._key_cache or other._key)
        return super().__ne__(other)

    def __getstate__(
        self,
    ) -> tuple[
        int,
        tuple[int, ...],
        tuple[str, int] | None,
        tuple[str, int] | None,
        tuple[str, int] | None,
        LocalType | None,
    ]:
        return (
            self._epoch,
            self._release,
            self._pre,
            self._post,
            self._dev,
            self._local,
        )

    def __setstate__(self, state: object) -> None:
        """Accepts every pickle layout this class ever had."""
        self._key_cache = self._hash_cache = None
        if isinstance(state, tuple) and len(state) == 2:
            # (None, {slot: value}): the default for __slots__, written by 26.0
            fields = state[1]
            if isinstance(fields, dict):
                state = (
                    fields["_epoch"],
                    fields["_release"],
                    fields.get("_pre"),
                    fields.get("_post"),
                    fields.get("_dev"),
                    fields.get("_local"),
                )
        elif isinstance(state, dict) and (old := state.get("_version")) is not None:
            # the instance __dict__ of releases before 26.0
            state = (old.epoch, old.release, old.pre, old.post, old.dev, old.local)
        if not (isinstance(state, tuple) and len(state) == 6):
            raise TypeError(f"Cannot restore Version from {state!r}")
        (
            self._epoch,
            self._release,
            self._pre,
            self._post,
            self._dev,
            self._local,
        ) = state

    @property
    @_deprecated("Version._version is private and will be removed soon")
    def _version(self) -> _Version:
        return _Version(
            self._epoch, self._release, self._dev, self._pre, self._post, self._local
        )

    @_version.setter
    @_deprecated("Version._version is private and will be removed soon")
    def _version(self, value: _Version) -> None:
        self.__setstate__({"_version": value})

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}({str(self)!r})>"

    def __str__(self) -> str:
        text = self.base_version
        if self._pre is not None:
            text += "%s%d" % self._pre
        if self._post is not None:
            text += f".post{self._post[1]}"
        if self._dev is not None:
            text += f".dev{self._dev[1]}"
        if self._local is not None:
            text += f"+{self.local}"
        return text

    @property
    def _str(self) -> str:
        return str(self)

    @property
    def epoch(self) -> int:
        return self._epoch

    @property
    def release(self) -> tuple[int, ...]:
        return self._release

    @property
    def pre(self) -> tuple[Literal["a", "b", "rc"], int] | None:
        return self._pre

    @property
    def post(self) -> int | None:
        return self._post[1] if self._post else None

    @property
    def dev(self) -> int | None:
        return self._dev[1] if self._dev else None

    @property
    def local(self) -> str | None:
        return ".".join(map(str, self._local)) if self._local else None

    @property
    def public(self) -> str:
        return str(self).split("+", 1)[0]

    @property
    def base_version(self) -> str:
        release = ".".join(map(str, self.release))
        return f"{self._epoch}!{release}" if self._epoch else release

    @property
    def is_prerelease(self) -> bool:
        return self._dev is not None or self._pre is not None

    @property
    def is_postrelease(self) -> bool:
        return self._post is not None

    @property
    def is_devrelease(self) -> bool:
        return self._dev is not None

    @property
    def major(self) -> int:
        return self._release[0] if self._release else 0

    @property
    def minor(self) -> int:
        return self._release[1] if len(self._release) >= 2 else 0

    @property
    def micro(self) -> int:
        return self._release[2] if len(self._release) >= 3 else 0


class _TrimmedRelease(Version):
    """A Version whose ``release`` (and so its text) has no trailing zeros."""

    __slots__ = ()

    def __init__(self, version: str | Version) -> None:
        if isinstance(version, Version):
            self.__setstate__(version.__getstate__())
            self._key_cache = version._key_cache
            self._hash_cache = version._hash_cache
        else:
            super().__init__(version)

    @property
    def release(self) -> tuple[int, ...]:
        release = self._release
        keep = len(release)
        while keep > 1 and not release[keep - 1]:
            keep -= 1
        return release[:keep]


def _parse_letter_version(
    letter: str | None, number: str | bytes | SupportsInt | None
) -> tuple[str, int] | None:
    if letter:
        return normalize_pre(letter), int(number or 0)
    # a bare number is the implicit post release syntax ("1.0-1")
    return ("post", int(number)) if number else None


_local_version_separators = re.compile(r"[\._-]")


def _parse_local_version(local: str | None) -> LocalType | None:
    if local is None:
        return None
    return tuple(
        int(part) if part.isdigit() else part.lower()
        for part in _local_version_separators.split(local)
    )


_PRE_RANK = {"a": 0, "b": 1, "rc": 2}
_PRE_RANK_DEV_ONLY = -1  # 1.0.dev0 sorts before 1.0a0
_PRE_RANK_STABLE = 3
_LOCAL_STR_RANK = -1  # alphanumeric local segments sort before numeric ones
_STABLE_SUFFIX = (_PRE_RANK_STABLE, 0, 0, 0, 1, 0)


def _cmpkey(
    epoch: int,
    release: tuple[int, ...],
    pre: tuple[str, int] | None,
    post: tuple[str, int] | None,
    dev: tuple[str, int] | None,
    local: LocalType | None,
) -> CmpKey:
    """(epoch, release without trailing zeros, suffix[, local]); the suffix is
    (pre rank, pre number, has post, post number, has no dev, dev number)."""
    keep = len(release)
    while keep and not release[keep - 1]:
        keep -= 1
    release = release[:keep]

    if pre is not None:
        rank, number = _PRE_RANK[pre[0]], pre[1]
    elif post is None and dev is not None:
        rank, number = _PRE_RANK_DEV_ONLY, 0
    elif post is None and local is None:
        return epoch, release, _STABLE_SUFFIX
    else:
        rank, number = _PRE_RANK_STABLE, 0
    suffix = (
        rank,
        number,
        *((0, 0) if post is None else (1, post[1])),
        *((1, 0) if dev is None else (0, dev[1])),
    )
    if local is None:
        return epoch, release, suffix
    return (
        epoch,
        release,
        suffix,
        tuple(
            (seg, "") if isinstance(seg, int) else (_LOCAL_STR_RANK, seg)
            for seg in local
        ),
    )
