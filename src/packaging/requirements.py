# This file is dual licensed under the terms of the Apache License, Version
# 2.0, and the BSD License. See the LICENSE file in the root of this repository
# for complete details.

from __future__ import annotations

__lazy_modules__ = {
    "copy",
    f"{__spec__.parent}._parser",
    f"{__spec__.parent}._tokenizer",
    f"{__spec__.parent}.markers",
    f"{__spec__.parent}.specifiers",
    f"{__spec__.parent}.utils",
}

import builtins
import copy
import sys
from typing import TYPE_CHECKING, Any

from ._parser import parse_requirement
from ._tokenizer import ParserSyntaxError
from .markers import Marker, _normalize_extra_values
from .specifiers import InvalidSpecifier, SpecifierSet
from .utils import canonicalize_name

if TYPE_CHECKING:
    from typing_extensions import Self

__all__ = ["InvalidRequirement", "Requirement"]


def __dir__() -> list[str]:
    return __all__


_UNSET: Any = object() if sys.version_info < (3, 15) else builtins.sentinel("_UNSET")  # type: ignore[attr-defined]


class InvalidRequirement(ValueError):
    pass


class Requirement:
    __slots__ = ("extras", "marker", "name", "specifier", "url")

    def __init__(self, requirement_string: str) -> None:
        try:
            parsed = parse_requirement(requirement_string)
            specifier = parsed.specifier
            if isinstance(specifier, str):
                specifier = SpecifierSet(specifier)
        except (ParserSyntaxError, InvalidSpecifier) as e:
            raise InvalidRequirement(str(e)) from e

        self.name: str = parsed.name
        self.url: str | None = parsed.url or None
        self.extras: set[str] = set(parsed.extras)
        self.specifier: SpecifierSet = specifier
        self.marker: Marker | None = parsed.marker and Marker._from_markers(
            _normalize_extra_values(parsed.marker)  # type: ignore[arg-type]
        )

    def __replace__(
        self,
        *,
        name: str = _UNSET,
        url: str | None = _UNSET,
        extras: set[str] = _UNSET,
        specifier: SpecifierSet = _UNSET,
        marker: Marker | None = _UNSET,
    ) -> Self:
        tmp = Requirement.__new__(Requirement)
        tmp.name = self.name if name is _UNSET else name
        tmp.url = self.url if url is _UNSET else url or None
        tmp.extras = self.extras if extras is _UNSET else extras
        tmp.specifier = self.specifier if specifier is _UNSET else specifier
        tmp.marker = self.marker if marker is _UNSET else marker

        text = str(tmp)
        result = self.__class__(text)
        if (result.name, result.url, result.extras) != (tmp.name, tmp.url, tmp.extras):
            raise InvalidRequirement(f"Replacement fields do not round-trip: {text!r}")
        # The text does not carry the prereleases overrides.
        result.specifier = copy.deepcopy(tmp.specifier)
        return result

    def __getstate__(self) -> tuple[str, bool | None, tuple[bool | None, ...]]:
        return (
            str(self),
            self.specifier._prereleases,
            tuple(s._prereleases for s in self.specifier._canonical_specs()),
        )

    def __setstate__(self, state: object) -> None:
        error = TypeError(f"Cannot restore Requirement from {state!r}")
        # Stable forms: the text, or (text, set prereleases[, each specifier's
        # prereleases in canonical order]). Before 26.2: the dict of the slots.
        if isinstance(state, dict) and state.keys() >= set(self.__slots__):
            for key in self.__slots__:
                setattr(self, key, state[key])
            return
        if isinstance(state, str):
            state = (state, None)
        if not (
            isinstance(state, tuple)
            and len(state) in (2, 3)
            and isinstance(state[0], str)
            and (state[1] is None or isinstance(state[1], bool))
        ):
            raise error
        try:
            tmp = Requirement(state[0])
        except InvalidRequirement as exc:
            raise error from exc
        if len(state) == 3 and state[2] is not None:
            specs = tmp.specifier._canonical_specs()
            inner = state[2]
            if (
                not isinstance(inner, tuple)
                or len(inner) != len(specs)
                or not all(p is None or isinstance(p, bool) for p in inner)
            ):
                raise error
            for spec, prereleases in zip(specs, inner, strict=True):
                spec._prereleases = prereleases
        tmp.specifier._prereleases = state[1]
        for key in self.__slots__:
            setattr(self, key, getattr(tmp, key))

    def __str__(self) -> str:
        text = self.name
        if self.extras:
            text += f"[{','.join(sorted(self.extras))}]"
        if self.specifier:
            text += str(self.specifier)
        if self.url:
            text += f" @ {self.url}"
            if self.marker:
                text += " "
        if self.marker:
            text += f"; {self.marker}"
        return text

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}({str(self)!r})>"

    def _key(self) -> tuple[Any, ...]:
        return (
            canonicalize_name(self.name),
            frozenset(canonicalize_name(e) for e in self.extras),
            self.specifier,
            self.url,
            self.marker,
        )

    def __hash__(self) -> int:
        return hash(self._key())

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Requirement):
            return NotImplemented
        return self._key() == other._key()
