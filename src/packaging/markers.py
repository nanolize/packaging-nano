# This file is dual licensed under the terms of the Apache License, Version
# 2.0, and the BSD License. See the LICENSE file in the root of this repository
# for complete details.

from __future__ import annotations

__lazy_modules__ = {
    "platform",
    f"{__spec__.parent}._parser",
    f"{__spec__.parent}._tokenizer",
    f"{__spec__.parent}.specifiers",
    f"{__spec__.parent}.utils",
}

import functools
import operator
import os
import platform
import sys
from collections.abc import Callable
from collections.abc import Set as AbstractSet
from typing import TYPE_CHECKING, Literal, TypedDict, cast

from ._parser import MarkerAtom, MarkerList, MarkerLogical, Op, Value, Variable
from ._parser import parse_marker
from ._tokenizer import ParserSyntaxError
from .specifiers import InvalidSpecifier, Specifier
from .utils import canonicalize_name

if TYPE_CHECKING:
    from collections.abc import Mapping

__all__ = [
    "Environment",
    "EvaluateContext",
    "InvalidMarker",
    "Marker",
    "UndefinedComparison",
    "UndefinedEnvironmentName",
    "default_environment",
    "prepare_environment",
]


def __dir__() -> list[str]:
    return __all__


EvaluateContext = Literal["metadata", "lock_file", "requirement"]

MARKERS_ALLOWING_SET = {"extras", "dependency_groups"}
MARKERS_REQUIRING_VERSION = {
    "implementation_version",
    "platform_release",
    "python_full_version",
    "python_version",
}


class InvalidMarker(ValueError):
    pass


class UndefinedComparison(ValueError):
    pass


class UndefinedEnvironmentName(KeyError):
    pass


class Environment(TypedDict):
    implementation_name: str
    implementation_version: str
    os_name: str
    platform_machine: str
    platform_release: str
    platform_system: str
    platform_version: str
    python_full_version: str
    platform_python_implementation: str
    python_version: str
    sys_platform: str


def _normalize_extra_values(marker: MarkerAtom | MarkerLogical) -> MarkerAtom:
    """extras and dependency_groups only when they are on the right."""
    if isinstance(marker, list):
        return [_normalize_extra_values(m) for m in marker]
    if isinstance(marker, tuple):
        lhs, op, rhs = marker
        if isinstance(lhs, Variable):
            if lhs.value == "extra" and isinstance(rhs, Value):
                rhs = Value(canonicalize_name(rhs.value))
        elif isinstance(rhs, Variable) and (
            rhs.value == "extra" or rhs.value in MARKERS_ALLOWING_SET
        ):
            lhs = Value(canonicalize_name(lhs.value))
        return lhs, op, rhs
    return marker  # type: ignore[return-value]


def _format_marker(marker: MarkerAtom | MarkerLogical, first: bool = True) -> str:
    if isinstance(marker, tuple):
        return " ".join(node.serialize() for node in marker)
    if isinstance(marker, str):
        return marker
    if len(marker) == 1 and isinstance(marker[0], (list, tuple)):
        return _format_marker(marker[0], first)
    inner = " ".join(_format_marker(m, False) for m in marker)
    return inner if first else f"({inner})"


def _operand(markers: MarkerList, op: MarkerLogical) -> MarkerList:
    """The marker's items when it is a chain of ``op``, else the marker as one group."""
    while len(markers) == 1 and isinstance(markers[0], list):
        markers = markers[0]
    return markers if all(m == op for m in markers[1::2]) else [markers]


_operators: dict[str, Callable[[str, str | AbstractSet[str]], bool]] = {
    "in": lambda lhs, rhs: lhs in rhs,
    "not in": lambda lhs, rhs: lhs not in rhs,
    "<": lambda _lhs, _rhs: False,
    "<=": operator.eq,
    "==": operator.eq,
    "!=": operator.ne,
    ">=": operator.eq,
    ">": lambda _lhs, _rhs: False,
}


def _eval_extra_set(extras: AbstractSet[str], op: Op, literal: str) -> bool:
    """An empty selection counts as the empty string."""
    if not extras:
        extras = {""}
    if op.value in ("==", "!="):
        return (literal in extras) == (op.value == "==")
    raise UndefinedComparison(f"Undefined {op!r} on {extras!r} and {literal!r}.")


def _eval_item(
    lhs: Variable | Value,
    op: Op,
    rhs: Variable | Value,
    environment: Mapping[str, str | AbstractSet[str]],
) -> bool:
    key = lhs.value if isinstance(lhs, Variable) else rhs.value
    try:
        found = environment[key]
    except KeyError:
        raise UndefinedEnvironmentName(key) from None
    left: str | AbstractSet[str]
    right: str | AbstractSet[str]
    if isinstance(lhs, Variable):
        left, right, literal = found, rhs.value, rhs.value
    else:
        left, right, literal = lhs.value, found, lhs.value

    if key == "extra" and isinstance(found, AbstractSet):
        return _eval_extra_set(found, op, literal)
    if not isinstance(left, str):
        if key == "extra":
            raise UndefinedComparison(f"Marker 'extra' must be a string, not {left!r}.")
        raise UndefinedComparison(
            f"Set-valued marker {key!r} can only be used "
            f'with the membership form (e.g. "<name>" in '
            f"{key}); it cannot appear on the left-hand "
            f"side of {op.value!r}."
        )
    if key == "extra":
        if not isinstance(right, str):
            raise UndefinedComparison(
                f"Marker 'extra' must be a string, not {right!r}."
            )
    elif key in MARKERS_ALLOWING_SET:
        if isinstance(right, str):
            raise UndefinedComparison(f"Marker {key!r} must be a set, not {right!r}.")
        left = canonicalize_name(left)
        right = {canonicalize_name(v) for v in right}

    if key in MARKERS_REQUIRING_VERSION:
        try:
            spec = Specifier(f"{op.value}{right}")
        except InvalidSpecifier:
            pass
        else:
            return spec.contains(left, prereleases=True)
    compare = _operators.get(op.value)
    if compare is None:
        raise UndefinedComparison(f"Undefined {op!r} on {left!r} and {right!r}.")
    return compare(left, right)


def _evaluate_markers(
    markers: MarkerList, environment: Mapping[str, str | AbstractSet[str]]
) -> bool:
    groups: list[list[bool]] = [[]]
    for marker in markers:
        if isinstance(marker, list):
            groups[-1].append(_evaluate_markers(marker, environment))
        elif isinstance(marker, tuple):
            groups[-1].append(_eval_item(*marker, environment))
        elif marker == "or":
            groups.append([])
        elif marker != "and":  # pragma: nocover
            raise TypeError(f"Unexpected marker {marker!r}")
    return any(all(group) for group in groups)


def _format_full_version(info: sys._version_info) -> str:
    version = f"{info.major}.{info.minor}.{info.micro}"
    if info.releaselevel != "final":
        version += info.releaselevel[0] + str(info.serial)
    return version


@functools.cache
def _cached_default_environment() -> Environment:
    """Shared: never mutate the result."""
    return {
        "implementation_name": sys.implementation.name,
        "implementation_version": _format_full_version(sys.implementation.version),
        "os_name": os.name,
        "platform_machine": platform.machine(),
        "platform_release": platform.release(),
        "platform_system": platform.system(),
        "platform_version": platform.version(),
        "python_full_version": platform.python_version(),
        "platform_python_implementation": platform.python_implementation(),
        "python_version": ".".join(platform.python_version_tuple()[:2]),
        "sys_platform": sys.platform,
    }


def _pep440_python_full_version(python_full_version: str) -> str:
    """platform.python_version() of an untagged build ends in a bare ``+``."""
    if python_full_version.endswith("+"):
        return f"{python_full_version}local"
    return python_full_version


def default_environment() -> Environment:
    return cast("Environment", dict(_cached_default_environment()))


def prepare_environment(
    environment: Mapping[str, str | AbstractSet[str]] | None = None,
    context: EvaluateContext = "metadata",
) -> dict[str, str | AbstractSet[str]]:
    env = cast("dict[str, str | AbstractSet[str]]", default_environment())
    if context == "lock_file":
        env |= {"extras": frozenset(), "dependency_groups": frozenset()}
    elif context == "metadata":
        env["extra"] = ""

    if environment is not None:
        env |= environment
        if "extra" in env:
            extra = env["extra"]
            if not extra:
                env["extra"] = ""
            elif isinstance(extra, str):
                env["extra"] = canonicalize_name(extra)
            else:
                env["extra"] = frozenset(canonicalize_name(name) for name in extra)

    env["python_full_version"] = _pep440_python_full_version(
        cast("str", env["python_full_version"])
    )
    return env


class Marker:
    __slots__ = ("_markers", "_serialized")

    def __init__(self, marker: str) -> None:
        self._markers: MarkerList = []
        self._serialized: str | None = None
        try:
            self._markers = _normalize_extra_values(parse_marker(marker))  # type: ignore[assignment]
        except ParserSyntaxError as e:
            raise InvalidMarker(str(e)) from e

    @classmethod
    def _from_markers(cls, markers: MarkerList) -> Marker:
        new = cls.__new__(cls)
        new._markers = markers
        new._serialized = None
        return new

    def __str__(self) -> str:
        if self._serialized is None:
            self._serialized = _format_marker(self._markers)
        return self._serialized

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}({str(self)!r})>"

    def __hash__(self) -> int:
        return hash(str(self))

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Marker):
            return NotImplemented
        return str(self) == str(other)

    def __getstate__(self) -> str:
        return str(self)

    def __setstate__(self, state: object) -> None:
        self._serialized = None
        # Pickles written before 26.2 hold the slots as a dict, bare or in a pair.
        slots = state[1] if isinstance(state, tuple) and len(state) == 2 else state
        if isinstance(state, str):
            try:
                self._markers = _normalize_extra_values(parse_marker(state))  # type: ignore[assignment]
                return
            except ParserSyntaxError as exc:
                raise TypeError(f"Cannot restore Marker from {state!r}") from exc
        if isinstance(slots, dict) and isinstance(slots.get("_markers"), list):
            self._markers = slots["_markers"]
            return
        raise TypeError(f"Cannot restore Marker from {state!r}")

    def _join(self, op: MarkerLogical, other: Marker) -> Marker:
        if not isinstance(other, Marker):
            return NotImplemented
        return self._from_markers(
            [*_operand(self._markers, op), op, *_operand(other._markers, op)]
        )

    def __and__(self, other: Marker) -> Marker:
        return self._join("and", other)

    def __or__(self, other: Marker) -> Marker:
        return self._join("or", other)

    def evaluate(
        self,
        environment: Mapping[str, str | AbstractSet[str]] | None = None,
        context: EvaluateContext = "metadata",
    ) -> bool:
        return _evaluate_markers(
            self._markers, prepare_environment(environment, context)
        )

    def evaluate_prepared(
        self, environment: Mapping[str, str | AbstractSet[str]]
    ) -> bool:
        """``environment`` is used as given: nothing is filled in or canonicalized."""
        return _evaluate_markers(self._markers, environment)
