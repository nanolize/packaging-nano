# This file is dual licensed under the terms of the Apache License, Version
# 2.0, and the BSD License. See the LICENSE file in the root of this repository
# for complete details.

# A range is a sorted sequence of disjoint (LowerBound, UpperBound) intervals.
from __future__ import annotations

import enum
from typing import TYPE_CHECKING, Any, Final

from .version import InvalidVersion, Version

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator, Sequence

__all__ = [
    "FULL_RANGE",
    "bounds_for_spec",
    "coerce_version",
    "filter_by_ranges",
    "intersect_ranges",
    "intersect_specifier_bounds",
    "least_version_above",
    "matches_bounds_only",
    "range_is_empty",
    "ranges_are_disjoint",
    "ranges_are_prerelease_only",
    "resolve_prereleases",
    "standard_ranges",
    "wildcard_ranges",
]

# The smallest PEP 440 version and the smallest final release.
MIN_VERSION: Final[Version] = Version("0.dev0")
MIN_RELEASE: Final[Version] = Version("0")

_BOUNDARY_INF: Final[float] = float("inf")


def trim_release(release: tuple[int, ...]) -> tuple[int, ...]:
    end = len(release)
    while end > 1 and not release[end - 1]:
        end -= 1
    return release[:end]


class BoundaryKind(enum.Enum):
    AFTER_LOCALS = enum.auto()  # just above V and every V+local
    AFTER_POSTS = enum.auto()  # just above V, its locals and its post releases


def _stem_test(version: Version, with_tail: bool) -> Callable[[Version], bool]:
    """Test for the same epoch, release (give or take trailing zeros) and pre
    segment as ``version``; with_tail also compares post and dev."""
    epoch, pre, tail = version.epoch, version.pre, (version.post, version.dev)
    stem = trim_release(version.release)
    length = len(stem)

    def same(other: Version) -> bool:
        release = other.release
        return (
            other.epoch == epoch
            and release[:length] == stem
            and not any(release[length:])
            and other.pre == pre
            and (not with_tail or (other.post, other.dev) == tail)
        )

    return same


class BoundaryVersion:
    """A point that is no version: the limit just above ``version`` and the
    versions that ``kind`` counts into its family."""

    __slots__ = ("_stem", "kind", "version")

    # Makes the bounds compare by value instead of by a Version's cached key.
    _key_cache: None = None

    def __init__(self, version: Version, kind: BoundaryKind) -> None:
        self.version = version
        self.kind = kind
        self._stem = _stem_test(version, kind is BoundaryKind.AFTER_LOCALS)

    def _is_family(self, other: Version) -> bool:
        return self._stem(other) and (
            self.kind is BoundaryKind.AFTER_LOCALS
            or other.dev == self.version.dev
            or other.post is not None
        )

    def _order_key(self) -> tuple[Any, ...]:
        epoch, release, suffix = self.version._key[:3]
        if self.kind is BoundaryKind.AFTER_POSTS:
            suffix = (*suffix[:2], 1, _BOUNDARY_INF, 1, 0)
        return epoch, release, suffix, _BOUNDARY_INF

    def __eq__(self, other: object) -> bool:
        if isinstance(other, BoundaryVersion):
            return self._order_key() == other._order_key()
        return NotImplemented

    def __lt__(self, other: BoundaryVersion | Version) -> bool:
        if isinstance(other, BoundaryVersion):
            return self._order_key() < other._order_key()
        return self.version < other and not self._is_family(other)

    def __gt__(self, other: BoundaryVersion | Version) -> bool:
        if isinstance(other, BoundaryVersion):
            return self._order_key() > other._order_key()
        return self.version >= other or self._is_family(other)

    # A boundary never equals a version, so these only negate the strict ones.
    def __le__(self, other: BoundaryVersion | Version) -> bool:
        return not self > other

    def __ge__(self, other: BoundaryVersion | Version) -> bool:
        return not self < other

    def __hash__(self) -> int:
        return hash(self._order_key())

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}({self.version!r}, {self.kind.name})"


if TYPE_CHECKING:
    _VersionOrBoundary = Version | BoundaryVersion | None


class _Bound:
    """One end of an interval; ``version`` None is the infinite end."""

    __slots__ = ("inclusive", "version")

    # +1 where the infinite end and an inclusive end sort first (lower bounds), else -1
    _first = 0

    def __init__(self, version: _VersionOrBoundary, inclusive: bool) -> None:
        self.version = version
        self.inclusive = inclusive and version is not None

    def _cmp(self, other: _Bound) -> int:
        """Negative, zero or positive, as this bound sorts before, with or after other."""
        mine, theirs = self.version, other.version
        if mine is None or theirs is None:
            return self._first * ((mine is not None) - (theirs is not None))
        my_key, their_key = mine._key_cache, theirs._key_cache
        if my_key is None or their_key is None:
            if mine != theirs:
                return -1 if mine < theirs else 1
        elif my_key != their_key:
            return -1 if my_key < their_key else 1
        return self._first * (other.inclusive - self.inclusive)

    def __eq__(self, other: object) -> bool:
        if type(other) is not type(self):
            return NotImplemented
        return self.version == other.version and self.inclusive == other.inclusive

    def __lt__(self, other: _Bound) -> bool:
        if type(other) is not type(self):
            return NotImplemented
        return self._cmp(other) < 0

    def __le__(self, other: _Bound) -> bool:
        if type(other) is not type(self):
            return NotImplemented
        return self._cmp(other) <= 0

    def __gt__(self, other: _Bound) -> bool:
        if type(other) is not type(self):
            return NotImplemented
        return self._cmp(other) > 0

    def __ge__(self, other: _Bound) -> bool:
        if type(other) is not type(self):
            return NotImplemented
        return self._cmp(other) >= 0

    def __hash__(self) -> int:
        return hash((self.version, self.inclusive))


class LowerBound(_Bound):
    # _above(v): whether version v satisfies this bound; None when unbounded
    __slots__ = ("_above",)
    _first = 1

    def __init__(self, version: _VersionOrBoundary, inclusive: bool) -> None:
        super().__init__(version, inclusive)
        self._above: Callable[[Version], bool] | None
        if version is None:
            self._above = None
        elif isinstance(version, BoundaryVersion):
            less = version.version.__lt__
            family = version._stem
            self._above = lambda v: less(v) and not family(v)
        else:
            self._above = version.__le__ if inclusive else version.__lt__

    def __repr__(self) -> str:
        bracket = "[" if self.inclusive else "("
        return f"<{self.__class__.__name__} {bracket}{self.version!r}>"


class UpperBound(_Bound):
    # _below(v): whether version v satisfies this bound; None when unbounded
    __slots__ = ("_below",)
    _first = -1

    def __init__(self, version: _VersionOrBoundary, inclusive: bool) -> None:
        super().__init__(version, inclusive)
        self._below: Callable[[Version], bool] | None
        if version is None:
            self._below = None
        elif (
            isinstance(version, BoundaryVersion)
            and version.kind is BoundaryKind.AFTER_LOCALS
        ):
            at_least = version.version.__ge__
            family = version._stem
            self._below = lambda v: at_least(v) or family(v)
        elif inclusive or isinstance(version, BoundaryVersion):
            self._below = version.__ge__
        else:
            self._below = version.__gt__

    def __repr__(self) -> str:
        bracket = "]" if self.inclusive else ")"
        return f"<{self.__class__.__name__} {self.version!r}{bracket}>"


Interval = tuple[LowerBound, UpperBound]

NEG_INF: Final[LowerBound] = LowerBound(None, False)
POS_INF: Final[UpperBound] = UpperBound(None, False)
FULL_RANGE: Final[tuple[Interval]] = ((NEG_INF, POS_INF),)


def _next_prefix_dev0(version: Version) -> Version:
    """1.2 -> 1.3.dev0: the smallest version past every 1.2.*."""
    *head, last = version.release
    return Version.from_parts(epoch=version.epoch, release=(*head, last + 1), dev=0)


def coerce_version(version: Version | str) -> Version | None:
    if isinstance(version, Version):
        return version
    try:
        return Version(version)
    except InvalidVersion:
        return None


def least_version_above(boundary: BoundaryVersion) -> Version | None:
    """The smallest version above the boundary, None if there is no smallest one."""
    base = boundary.version
    if boundary.kind is BoundaryKind.AFTER_LOCALS:
        if base.dev is not None:
            return base.__replace__(dev=base.dev + 1, local=None)
        post = 0 if base.post is None else base.post + 1
        return base.__replace__(post=post, dev=0, local=None)
    if base.pre is not None:
        letter, number = base.pre
        return base.__replace__(pre=(letter, number + 1), post=None, dev=0, local=None)
    # past all post releases of a final release comes the next release, which has no least one
    return None


def range_is_empty(lower: LowerBound, upper: UpperBound) -> bool:
    low, high = lower.version, upper.version
    if high is None:
        return False
    if low is None:
        return (
            not upper.inclusive and isinstance(high, Version) and high <= MIN_VERSION
        )
    if isinstance(low, BoundaryVersion):
        successor = least_version_above(low)
        if successor is not None:
            if high == successor:
                return not upper.inclusive
            return high < successor
    if low == high:
        return not (lower.inclusive and upper.inclusive)
    return low > high


def intersect_ranges(
    left: Sequence[Interval], right: Sequence[Interval]
) -> list[Interval]:
    result: list[Interval] = []
    i = j = 0
    while i < len(left) and j < len(right):
        left_lower, left_upper = left[i]
        right_lower, right_upper = right[j]
        lower = max(left_lower, right_lower)
        upper = min(left_upper, right_upper)
        if not range_is_empty(lower, upper):
            result.append((lower, upper))
        # whichever interval ends first cannot meet anything further
        if left_upper < right_upper:
            i += 1
        else:
            j += 1
    return result


def ranges_are_disjoint(left: Sequence[Interval], right: Sequence[Interval]) -> bool:
    i = j = 0
    while i < len(left) and j < len(right):
        if range_is_empty(left[i][0], right[j][1]):
            j += 1
        elif range_is_empty(right[j][0], left[i][1]):
            i += 1
        else:
            return False
    return True


def filter_by_ranges(
    ranges: Sequence[Interval],
    iterable: Iterable[Any],
    key: Callable[[Any], Version | str] | None,
    prereleases: bool | None,
    region: Sequence[Interval] = (),
) -> Iterator[Any]:
    """Yield the items whose version lies in ``ranges``; unparsable ones are dropped.

    With prereleases None, pre-releases come only when no final release matched
    (then all at the end), except those inside ``region``, which always come.
    """
    held_back: list[Any] = []
    found_final = prereleases is not None
    for item in iterable:
        parsed = coerce_version(item if key is None else key(item))
        if parsed is None or (prereleases is False and parsed.is_prerelease):
            continue
        for lower, upper in ranges:
            above = lower._above
            if above is not None and not above(parsed):
                break
            below = upper._below
            if below is None or below(parsed):
                if prereleases is not None:
                    yield item
                elif not parsed.is_prerelease:
                    found_final = True
                    yield item
                elif region and matches_bounds_only(region, parsed):
                    yield item
                elif not found_final:
                    held_back.append(item)
                break
    if not found_final:
        yield from held_back


def _lowest_release_at_or_above(value: Version | BoundaryVersion | None) -> Version:
    if value is None:
        return MIN_RELEASE
    version = value.version if isinstance(value, BoundaryVersion) else value
    if version.pre is not None:
        return version.__replace__(pre=None, post=None, dev=None, local=None)
    if version.dev is not None:
        return version.__replace__(dev=None, local=None)
    if value is version:
        return version
    post = 0 if version.post is None else version.post + 1
    return version.__replace__(post=post, local=None)


def ranges_are_prerelease_only(ranges: Sequence[Interval]) -> bool:
    """Whether no interval holds a final or post release."""
    for lower, upper in ranges:
        nearest = _lowest_release_at_or_above(lower.version)
        if (
            upper.version is None
            or nearest < upper.version
            or (nearest == upper.version and upper.inclusive)
        ):
            return False
    return True


def wildcard_ranges(op: str, base: Version) -> list[Interval]:
    """Ranges of ``==base.*`` or, for any other operator, ``!=base.*``."""
    lower = Version.from_parts(epoch=base.epoch, release=base.release, dev=0)
    upper = _next_prefix_dev0(base)
    if op == "==":
        return [(LowerBound(lower, True), UpperBound(upper, False))]
    return [(NEG_INF, UpperBound(lower, False)), (LowerBound(upper, True), POS_INF)]


def standard_ranges(op: str, version: Version, has_local: bool) -> list[Interval]:
    """Ranges of a non-wildcard specifier, ignoring its pre-release policy."""
    if op == ">=":
        return [(LowerBound(version, True), POS_INF)]

    if op == "<":
        # <V also keeps out the pre-releases of V, unless V is one itself
        bound = (
            version if version.is_prerelease else version.__replace__(dev=0, local=None)
        )
        if bound <= MIN_VERSION:
            return []
        return [(NEG_INF, UpperBound(bound, False))]

    if op == "~=":
        prefix = version.__replace__(release=version.release[:-1])
        return [
            (LowerBound(version, True), UpperBound(_next_prefix_dev0(prefix), False))
        ]

    after_locals = BoundaryVersion(version, BoundaryKind.AFTER_LOCALS)
    if op == "<=":
        return [(NEG_INF, UpperBound(after_locals, True))]

    if op == ">":
        # >V keeps out V's post releases, unless V is a dev or post release itself
        if version.dev is None and version.post is None:
            boundary = BoundaryVersion(version, BoundaryKind.AFTER_POSTS)
            return [(LowerBound(boundary, False), POS_INF)]
        return [(LowerBound(least_version_above(after_locals), True), POS_INF)]

    # a specifier without a local segment also matches every local of its version
    upper = version if has_local else after_locals
    if op == "==":
        return [(LowerBound(version, True), UpperBound(upper, True))]
    if op == "!=":
        return [
            (NEG_INF, UpperBound(version, False)),
            (LowerBound(upper, False), POS_INF),
        ]
    raise ValueError(f"Unknown operator: {op!r}")


def bounds_for_spec(op: str, version_str: str, version: Version) -> list[Interval]:
    """``version`` is the parsed ``version_str``, without its ``.*`` if it has one."""
    if version_str.endswith(".*"):
        return wildcard_ranges(op, version)
    return standard_ranges(op, version, "+" in version_str)


def intersect_specifier_bounds(
    per_specifier_ranges: Iterable[Sequence[Interval]],
) -> Sequence[Interval]:
    result: Sequence[Interval] | None = None
    for ranges in per_specifier_ranges:
        if result is None:
            result = ranges
        else:
            result = intersect_ranges(result, ranges)
            if not result:
                break
    if result is None:
        raise RuntimeError("intersect_specifier_bounds called with no specifiers")
    return result


def matches_bounds_only(ranges: Sequence[Interval], version: Version) -> bool:
    for lower, upper in ranges:
        above = lower._above
        if above is not None and not above(version):
            return False
        below = upper._below
        if below is None or below(version):
            return True
    return False


def resolve_prereleases(
    configured: bool | None, autodetected: bool | None
) -> bool | None:
    """The explicit setting wins; detection can only turn pre-releases on."""
    if configured is not None:
        return configured
    return True if autodetected else None
