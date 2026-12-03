# This file is dual licensed under the terms of the Apache License, Version
# 2.0, and the BSD License. See the LICENSE file in the root of this repository
# for complete details.

from __future__ import annotations

__lazy_modules__ = {f"{__spec__.parent}._ranges", f"{__spec__.parent}.utils"}

import abc
import builtins
import re
import sys
import typing
from typing import TYPE_CHECKING, Any, TypeVar

from ._ranges import (
    FULL_RANGE,
    bounds_for_spec,
    coerce_version,
    filter_by_ranges,
    intersect_specifier_bounds,
    matches_bounds_only,
    ranges_are_prerelease_only,
    resolve_prereleases,
    trim_release,
)
from .utils import canonicalize_version
from .version import Version

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator, Sequence

    from typing_extensions import Self

    from . import ranges
    from ._ranges import Interval

__all__ = ["BaseSpecifier", "InvalidSpecifier", "Specifier", "SpecifierSet"]


def __dir__() -> list[str]:
    return __all__


T = TypeVar("T")
UnparsedVersion = Version | str
UnparsedVersionVar = TypeVar("UnparsedVersionVar", bound=UnparsedVersion)

_UNSET: Any = object() if sys.version_info < (3, 15) else builtins.sentinel("_UNSET")  # type: ignore[attr-defined]

_COMPARE: dict[str, Callable[[Version, Version], bool]] = {
    ">=": Version.__ge__,
    "<=": Version.__le__,
    "==": Version.__eq__,
    "!=": Version.__ne__,
}


def _is_pre(value: object) -> bool:
    return value is None or isinstance(value, bool)


def _state_candidates(
    state: object, key: str, missing_pre: object
) -> Iterator[tuple[Any, Any, bool]]:
    """Yield (value, prereleases, legacy) readings of a pickle state: the 2-tuple,
    then the attribute dict of pickles from before 26.2 (bare or state[1])."""
    if isinstance(state, tuple) and len(state) == 2:
        yield (*state, False)
        state = state[1]
    if isinstance(state, dict):
        yield state.get(key, ()), state.get("_prereleases", missing_pre), True


def _repr(spec: Specifier | SpecifierSet) -> str:
    pre = (
        "" if spec._prereleases is None else f", prereleases={spec.prereleases!r}"
    )
    return f"<{spec.__class__.__name__}({str(spec)!r}{pre})>"


def _fast_match(specifier: Specifier, parsed: Version) -> bool | None:
    """None when the ranges are needed; the pre-release policy is the caller's."""
    op, version = specifier._spec
    if version.endswith(".*") or parsed.local is not None:
        return None
    compare = _COMPARE.get(op)
    if compare is not None:
        return compare(parsed, specifier._version())
    if op in ("<", ">"):
        spec = specifier._version()
        if parsed.epoch != spec.epoch or trim_release(parsed.release) != trim_release(
            spec.release
        ):
            return parsed < spec if op == "<" else parsed > spec
    return None


class InvalidSpecifier(ValueError):
    pass


class BaseSpecifier(metaclass=abc.ABCMeta):
    __slots__ = ()
    __match_args__ = ("_str",)

    @property
    def _str(self) -> str:
        return str(self)

    @abc.abstractmethod
    def __str__(self) -> str: ...

    @abc.abstractmethod
    def __hash__(self) -> int: ...

    @abc.abstractmethod
    def __eq__(self, other: object) -> bool: ...

    @property
    @abc.abstractmethod
    def prereleases(self) -> bool | None: ...

    @prereleases.setter  # noqa: B027
    def prereleases(self, value: bool) -> None: ...

    @abc.abstractmethod
    def contains(self, item: str, prereleases: bool | None = None) -> bool: ...

    @typing.overload
    def filter(
        self,
        iterable: Iterable[UnparsedVersionVar],
        prereleases: bool | None = None,
        key: None = ...,
    ) -> Iterator[UnparsedVersionVar]: ...

    @typing.overload
    def filter(
        self,
        iterable: Iterable[T],
        prereleases: bool | None = None,
        key: Callable[[T], UnparsedVersion] = ...,
    ) -> Iterator[T]: ...

    @abc.abstractmethod
    def filter(
        self,
        iterable: Iterable[Any],
        prereleases: bool | None = None,
        key: Callable[[Any], UnparsedVersion] | None = None,
    ) -> Iterator[Any]: ...


_PRE = r"(?a:[-_.]?(alpha|beta|preview|pre|a|b|c|rc)[-_.]?[0-9]*)?"
_POST = r"(?a:(?:-[0-9]+)|(?:[-_.]?(post|rev|r)[-_.]?[0-9]*))?"
_DEV = r"(?a:[-_.]?dev[-_.]?[0-9]*)?"
_RELEASE = r"\s*v?(?:[0-9]+!)?[0-9]+(?:\.[0-9]+)"


class Specifier(BaseSpecifier):
    __slots__ = ("_canonical", "_parsed", "_prereleases", "_ranges", "_spec")

    _specifier_regex_str = (
        r"(?:===\s*[^\s;)]+"
        rf"|(?:==|!=){_RELEASE}*"
        rf"(?:\.\*|{_PRE}{_POST}{_DEV}(?a:\+[a-z0-9]+(?:[-_.][a-z0-9]+)*)?)?"
        rf"|~={_RELEASE}+{_PRE}{_POST}{_DEV}"
        rf"|(?:<=|>=|<|>){_RELEASE}*{_PRE}{_POST}{_DEV})"
    )
    _regex = re.compile(r"\s*" + _specifier_regex_str + r"\s*", re.IGNORECASE)

    def __init__(self, spec: str = "", prereleases: bool | None = None) -> None:
        if not self._regex.fullmatch(spec):
            raise InvalidSpecifier(f"Invalid specifier: {spec!r}")
        spec = spec.strip()
        size = 3 if spec.startswith("===") else 2 if spec[1] == "=" else 1
        self._spec: tuple[str, str] = (spec[:size], spec[size:].strip())
        self._prereleases = prereleases
        self._parsed: Any = _UNSET
        self._ranges: Sequence[Interval] | None = None
        self._canonical: tuple[str, str] | None = None

    def __replace__(
        self,
        *,
        operator: str = _UNSET,
        version: str = _UNSET,
        prereleases: bool | None = _UNSET,
    ) -> Self:
        if operator is _UNSET:
            operator = self.operator
        if version is _UNSET:
            version = self.version
        if prereleases is _UNSET:
            prereleases = self._prereleases
        if (operator, version) == self._spec and prereleases == self._prereleases:
            return self
        return self.__class__(f"{operator}{version}", prereleases=prereleases)

    def _version(self) -> Version | None:
        """None only for an ``===`` text that is no version."""
        if self._parsed is _UNSET:
            op, version = self._spec
            self._parsed = coerce_version(
                version if op == "===" else version.removesuffix(".*")
            )
        return self._parsed

    def _to_ranges(self) -> Sequence[Interval]:
        """``===`` is the full range: its text is matched separately."""
        if self._ranges is None:
            op, version = self._spec
            self._ranges = (
                FULL_RANGE
                if op == "==="
                else bounds_for_spec(op, version, self._version())
            )
        return self._ranges

    @property
    def prereleases(self) -> bool | None:
        if self._prereleases is not None:
            return self._prereleases
        op, version = self._spec
        if op == "!=" or (op == "==" and version.endswith(".*")):
            return False
        parsed = self._version()
        return None if parsed is None else parsed.is_prerelease

    @prereleases.setter
    def prereleases(self, value: bool | None) -> None:
        self._prereleases = value

    def __getstate__(self) -> tuple[tuple[str, str], bool | None]:
        return (self._spec, self._prereleases)

    def __setstate__(self, state: object) -> None:
        self._parsed = _UNSET
        self._ranges = None
        self._canonical = None
        for spec, pre, _ in _state_candidates(state, "_spec", "invalid"):
            if (
                isinstance(spec, tuple)
                and len(spec) == 2
                and isinstance(spec[0], str)
                and isinstance(spec[1], str)
                and _is_pre(pre)
            ):
                self._spec = spec
                self._prereleases = pre
                return
        raise TypeError(f"Cannot restore Specifier from {state!r}")

    @property
    def operator(self) -> str:
        return self._spec[0]

    @property
    def version(self) -> str:
        return self._spec[1]

    def __repr__(self) -> str:
        return _repr(self)

    def __str__(self) -> str:
        return "".join(self._spec)

    @property
    def _canonical_spec(self) -> tuple[str, str]:
        if self._canonical is None:
            op, version = self._spec
            if op != "===" and not version.endswith(".*"):
                version = canonicalize_version(
                    self._version(), strip_trailing_zero=op != "~="
                )
            self._canonical = (op, version)
        return self._canonical

    def __hash__(self) -> int:
        return hash(self._canonical_spec)

    def __eq__(self, other: object) -> bool:
        if isinstance(other, str):
            try:
                other = self.__class__(str(other))
            except InvalidSpecifier:
                return NotImplemented
        elif not isinstance(other, self.__class__):
            return NotImplemented
        return self._canonical_spec == other._canonical_spec

    def __contains__(self, item: str | Version) -> bool:
        return self.contains(item)

    def contains(self, item: UnparsedVersion, prereleases: bool | None = None) -> bool:
        if self._spec[0] == "===":
            return bool(list(self.filter([item], prereleases=prereleases)))
        parsed = coerce_version(item)
        if parsed is None:
            return False
        if prereleases is None:
            prereleases = resolve_prereleases(self._prereleases, self.prereleases)
        if prereleases is False and parsed.is_prerelease:
            return False
        match = _fast_match(self, parsed)
        if match is None:
            match = matches_bounds_only(self._to_ranges(), parsed)
        return match

    @typing.overload
    def filter(
        self,
        iterable: Iterable[UnparsedVersionVar],
        prereleases: bool | None = None,
        key: None = ...,
    ) -> Iterator[UnparsedVersionVar]: ...

    @typing.overload
    def filter(
        self,
        iterable: Iterable[T],
        prereleases: bool | None = None,
        key: Callable[[T], UnparsedVersion] = ...,
    ) -> Iterator[T]: ...

    def filter(
        self,
        iterable: Iterable[Any],
        prereleases: bool | None = None,
        key: Callable[[Any], UnparsedVersion] | None = None,
    ) -> Iterator[Any]:
        if prereleases is None:
            prereleases = resolve_prereleases(self._prereleases, self.prereleases)
        if self.operator != "===":
            return filter_by_ranges(self._to_ranges(), iterable, key, prereleases)
        wanted = self.version.lower()
        return _filter_prereleases(
            (
                item
                for item in iterable
                if str(item if key is None else key(item)).lower() == wanted
            ),
            key,
            prereleases,
        )


def _filter_prereleases(
    matches: Iterable[Any],
    key: Callable[[Any], UnparsedVersion] | None,
    prereleases: bool | None,
) -> Iterator[Any]:
    if prereleases:
        return iter(matches)
    if prereleases is None:
        return _prereleases_as_fallback(matches, key)
    return (
        item
        for item in matches
        if (parsed := coerce_version(item if key is None else key(item))) is None
        or not parsed.is_prerelease
    )


def _prereleases_as_fallback(
    iterable: Iterable[Any], key: Callable[[Any], UnparsedVersion] | None
) -> Iterator[Any]:
    """Pre-releases only when there is no final; a text that is no version
    counts as a final once one was seen and as a pre-release until then."""
    held: list[Any] = []
    texts: list[Any] = []
    found_final = False
    for item in iterable:
        parsed = coerce_version(item if key is None else key(item))
        if found_final:
            if parsed is None or not parsed.is_prerelease:
                yield item
        elif parsed is None:
            texts.append(item)
            held.append(item)
        elif parsed.is_prerelease:
            held.append(item)
        else:
            yield from texts
            found_final = True
            yield item
    if not found_final:
        yield from held


class SpecifierSet(BaseSpecifier):
    __slots__ = (
        "_canonicalized",
        "_has_arbitrary",
        "_is_unsatisfiable",
        "_prereleases",
        "_ranges",
        "_specs",
    )

    def __init__(
        self,
        specifiers: str | Iterable[Specifier | str] = "",
        prereleases: bool | None = None,
    ) -> None:
        if isinstance(specifiers, str):
            specs = tuple(
                [Specifier(s) for part in specifiers.split(",") if (s := part.strip())]
            )
            has_arbitrary = "===" in specifiers
        else:
            specs = tuple(
                [s if isinstance(s, Specifier) else Specifier(s) for s in specifiers]
            )
            has_arbitrary = any(s._spec[0] == "===" for s in specs)
        self._set(specs, prereleases, has_arbitrary)

    def _set(
        self, specs: tuple[Specifier, ...], prereleases: bool | None, has_arbitrary: bool
    ) -> None:
        self._specs = specs
        self._prereleases = prereleases
        self._has_arbitrary = has_arbitrary
        self._canonicalized = len(specs) <= 1
        self._is_unsatisfiable: bool | None = None
        self._ranges: Sequence[Interval] | None = None

    def __replace__(
        self,
        *,
        specifiers: str | Iterable[Specifier | str] = _UNSET,
        prereleases: bool | None = _UNSET,
    ) -> Self:
        if prereleases is _UNSET:
            prereleases = self._prereleases
        if specifiers is _UNSET:
            if prereleases == self._prereleases:
                return self
            specifiers = self._specs
        return self.__class__(specifiers, prereleases=prereleases)

    def _canonical_specs(self) -> tuple[Specifier, ...]:
        if not self._canonicalized:
            self._specs = tuple(dict.fromkeys(sorted(self._specs, key=str)))
            self._canonicalized = True
        return self._specs

    @property
    def prereleases(self) -> bool | None:
        if self._prereleases is not None:
            return self._prereleases
        return True if any(s.prereleases for s in self._specs) else None

    @prereleases.setter
    def prereleases(self, value: bool | None) -> None:
        self._prereleases = value
        self._is_unsatisfiable = None

    def __getstate__(self) -> tuple[tuple[Specifier, ...], bool | None]:
        return (self._specs, self._prereleases)

    def __setstate__(self, state: object) -> None:
        for specs, pre, legacy in _state_candidates(state, "_specs", None):
            if legacy and isinstance(specs, frozenset):
                specs = tuple(sorted(specs, key=str))
            if (
                isinstance(specs, tuple)
                and all(isinstance(s, Specifier) for s in specs)
                and _is_pre(pre)
            ):
                self._set(specs, pre, any(s._spec[0] == "===" for s in specs))
                return
        raise TypeError(f"Cannot restore SpecifierSet from {state!r}")

    def __repr__(self) -> str:
        return _repr(self)

    def __str__(self) -> str:
        return ",".join(map(str, self._canonical_specs()))

    def __hash__(self) -> int:
        return hash(self._canonical_specs())

    def __and__(self, other: SpecifierSet | str) -> SpecifierSet:
        if isinstance(other, str):
            other = SpecifierSet(other)
        elif not isinstance(other, SpecifierSet):
            return NotImplemented
        mine, theirs = self._prereleases, other._prereleases
        if mine is None or mine == theirs:
            mine = theirs
        elif theirs is not None:
            raise ValueError(
                "Cannot combine SpecifierSets with True and False prerelease overrides."
            )
        result = SpecifierSet()
        result._set(
            self._specs + other._specs,
            mine,
            self._has_arbitrary or other._has_arbitrary,
        )
        return result

    def __eq__(self, other: object) -> bool:
        if isinstance(other, (str, Specifier)):
            other = SpecifierSet(str(other))
        elif not isinstance(other, SpecifierSet):
            return NotImplemented
        return self._canonical_specs() == other._canonical_specs()

    def __len__(self) -> int:
        return len(self._specs)

    def __iter__(self) -> Iterator[Specifier]:
        return iter(self._specs)

    def _get_ranges(self) -> Sequence[Interval]:
        """Needs at least one specifier."""
        if self._ranges is None:
            self._ranges = intersect_specifier_bounds(
                s._to_ranges() for s in self._specs
            )
        return self._ranges

    def is_unsatisfiable(self) -> bool:
        if self._is_unsatisfiable is None:
            self._is_unsatisfiable = bool(self._specs) and (
                not self._get_ranges()
                or self._arbitrary_unsatisfiable()
                or (
                    self.prereleases is False
                    and ranges_are_prerelease_only(self._get_ranges())
                )
            )
        return self._is_unsatisfiable

    def _arbitrary_unsatisfiable(self) -> bool:
        texts = {s.version.lower() for s in self._specs if s.operator == "==="}
        if len(texts) != 1:
            return bool(texts)
        candidate = coerce_version(texts.pop())
        if candidate is None:
            return not all(s.operator == "===" for s in self._specs)
        if self.prereleases is False and candidate.is_prerelease:
            return True
        return not all(
            s.contains(candidate) for s in self._specs if s.operator != "==="
        )

    def to_range(self) -> ranges.VersionRange:
        from .ranges import VersionRange  # noqa: PLC0415

        return VersionRange._from_specifier_set(self)

    def _relation_ranges(
        self, other: SpecifierSet
    ) -> tuple[ranges.VersionRange, ranges.VersionRange]:
        if not isinstance(other, SpecifierSet):
            raise TypeError("expected a SpecifierSet")
        if self._has_arbitrary or other._has_arbitrary:
            raise ValueError("set relations do not support === specifiers")
        return self.to_range(), other.to_range()

    def is_subset(self, other: SpecifierSet) -> bool:
        mine, theirs = self._relation_ranges(other)
        return mine.is_subset(theirs)

    def is_superset(self, other: SpecifierSet) -> bool:
        mine, theirs = self._relation_ranges(other)
        return mine.is_superset(theirs)

    def is_disjoint(self, other: SpecifierSet) -> bool:
        mine, theirs = self._relation_ranges(other)
        return mine.is_disjoint(theirs)

    def __contains__(self, item: UnparsedVersion) -> bool:
        return self.contains(item)

    def contains(
        self,
        item: UnparsedVersion,
        prereleases: bool | None = None,
        installed: bool | None = None,
    ) -> bool:
        version = coerce_version(item)
        if version is None or (self._has_arbitrary and not isinstance(item, Version)):
            check: UnparsedVersion = item
        else:
            check = version
        if version is not None:
            if installed and version.is_prerelease:
                prereleases = True
            if not self._has_arbitrary and version.local is None and self._specs:
                if version.is_prerelease and (
                    prereleases is False
                    or (prereleases is None and self._prereleases is False)
                ):
                    return False
                if self._ranges is None:
                    for spec in self._specs:
                        match = _fast_match(spec, version)
                        if match is None:
                            break
                        if not match:
                            return False
                    else:
                        return True
                return matches_bounds_only(self._get_ranges(), version)
        return bool(list(self.filter([check], prereleases=prereleases)))

    @typing.overload
    def filter(
        self,
        iterable: Iterable[UnparsedVersionVar],
        prereleases: bool | None = None,
        key: None = ...,
    ) -> Iterator[UnparsedVersionVar]: ...

    @typing.overload
    def filter(
        self,
        iterable: Iterable[T],
        prereleases: bool | None = None,
        key: Callable[[T], UnparsedVersion] = ...,
    ) -> Iterator[T]: ...

    def filter(
        self,
        iterable: Iterable[Any],
        prereleases: bool | None = None,
        key: Callable[[Any], UnparsedVersion] | None = None,
    ) -> Iterator[Any]:
        if prereleases is None:
            prereleases = self.prereleases
        specs = self._specs
        if specs and not self._has_arbitrary:
            return filter_by_ranges(self._get_ranges(), iterable, key, prereleases)
        if specs:
            iterable = (
                item
                for item in iterable
                if all(
                    s.contains(item if key is None else key(item), prereleases=True)
                    for s in specs
                )
            )
        return _filter_prereleases(iterable, key, prereleases)
