# This file is dual licensed under the terms of the Apache License, Version
# 2.0, and the BSD License. See the LICENSE file in the root of this repository
# for complete details.

from __future__ import annotations

__lazy_modules__ = {"bisect", f"{__spec__.parent}._ranges"}

import bisect
import enum
import operator
import typing
from typing import TYPE_CHECKING, Any, TypeVar

from ._ranges import (
    FULL_RANGE,
    MIN_VERSION,
    NEG_INF,
    POS_INF,
    BoundaryKind,
    BoundaryVersion,
    LowerBound,
    UpperBound,
    coerce_version,
    filter_by_ranges,
    intersect_ranges,
    least_version_above,
    matches_bounds_only,
    range_is_empty,
    ranges_are_disjoint,
    ranges_are_prerelease_only,
    trim_release,
)
from .version import Version

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator, Sequence

    from ._ranges import Interval
    from .specifiers import SpecifierSet

__all__ = ["RangeRelation", "VersionRange"]

T = TypeVar("T")
UnparsedVersion = Version | str
UnparsedVersionVar = TypeVar("UnparsedVersionVar", bound=UnparsedVersion)

_AFTER_LOCALS = BoundaryKind.AFTER_LOCALS


class RangeRelation(enum.Enum):
    """How a range ``self`` stands to a range ``other``."""

    EMPTY = enum.auto()  # self has no members
    SUBSET = enum.auto()  # self has members, all of them in other
    DISJOINT = enum.auto()  # self has members, none of them in other
    OVERLAPPING = enum.auto()  # they share a member and self has one other lacks

    @property
    def is_subset(self) -> bool:
        return self in (RangeRelation.EMPTY, RangeRelation.SUBSET)

    @property
    def is_disjoint(self) -> bool:
        return self in (RangeRelation.EMPTY, RangeRelation.DISJOINT)

    def __repr__(self) -> str:
        return f"{type(self).__name__}.{self.name}"


# Most "!=" fragments to_specifier_set writes for one gap between intervals or
# one run of dev releases; a range that needs more has no specifier form.
_MAX_EXCLUSION_RUN = 128


def __dir__() -> list[str]:
    return __all__


def _just_above(upper: UpperBound) -> LowerBound:
    return LowerBound(upper.version, not upper.inclusive)


def _just_below(lower: LowerBound) -> UpperBound:
    return UpperBound(lower.version, not lower.inclusive)


def _union_ranges(left: Sequence[Interval], right: Sequence[Interval]) -> list[Interval]:
    if not (left and right):
        return list(left or right)
    merged: list[Interval] = []
    # the sort is stable and both inputs are sorted, so this is a merge
    for lower, upper in sorted([*left, *right], key=operator.itemgetter(0)):
        if merged:
            start, end = merged[-1]
            low, high = lower.version, end.version
            if high is None or low is None or high > low:
                joined = True
            elif high == low:
                joined = end.inclusive or lower.inclusive
            else:
                # no version may lie between the two, e.g. 1.0 and 1.0.post0.dev0
                joined = range_is_empty(_just_above(end), _just_below(lower))
            if joined:
                merged[-1] = (start, max(end, upper))
                continue
        merged.append((lower, upper))
    return merged


def _complement_ranges(ranges: Sequence[Interval]) -> list[Interval]:
    if not ranges:
        return list(FULL_RANGE)
    result: list[Interval] = []
    first, last = ranges[0][0], ranges[-1][1]
    if first.version is not None:
        result.append((NEG_INF, _just_below(first)))
    for (_, end), (start, _) in zip(ranges, ranges[1:]):
        result.append((_just_above(end), _just_below(start)))
    if last.version is not None:
        result.append((_just_above(last), POS_INF))
    return result


def _difference_ranges(
    left: tuple[Interval, ...], right: tuple[Interval, ...]
) -> Iterator[Interval]:
    if right == FULL_RANGE:
        return
    j = 0
    for lower, upper in left:
        # ``lower`` moves up past each piece of ``right`` that is cut out
        while j < len(right):
            cut_lower, cut_upper = right[j]
            if range_is_empty(lower, cut_upper):
                j += 1
                continue
            if range_is_empty(cut_lower, upper):
                break
            if lower < cut_lower:
                kept = (lower, _just_below(cut_lower))
                if not range_is_empty(*kept):
                    yield kept
            if cut_upper >= upper:
                # the cut reaches past this interval and may reach into the next
                lower = None
                break
            lower = _just_above(cut_upper)
            j += 1
        if lower is not None and not range_is_empty(lower, upper):
            yield lower, upper


def _relate_bounds(
    left: tuple[Interval, ...], right: tuple[Interval, ...]
) -> RangeRelation:
    if not left:
        return RangeRelation.EMPTY
    covered = i = j = 0
    while i < len(left) and j < len(right):
        left_lower, left_upper = left[i]
        right_lower, right_upper = right[j]
        # the overlap of the two intervals, and whether it is all of the left one
        whole = not left_lower < right_lower
        lower = left_lower if whole else right_lower
        if right_upper < left_upper:
            upper = right_upper
            j += 1
            whole = False
        else:
            upper = left_upper
            i += 1
        if not range_is_empty(lower, upper):
            if not whole:
                return RangeRelation.OVERLAPPING
            covered += 1
    if covered == len(left):
        return RangeRelation.SUBSET
    return RangeRelation.OVERLAPPING if covered else RangeRelation.DISJOINT


def _canonical_floor(bounds: tuple[Interval, ...]) -> tuple[Interval, ...]:
    """Write a first interval that starts at the smallest version as unbounded."""
    if not bounds:
        return bounds
    lower, upper = bounds[0]
    if range_is_empty(NEG_INF, upper):
        return bounds[1:]
    if (
        lower.inclusive
        and isinstance(lower.version, Version)
        and lower.version <= MIN_VERSION
    ):
        return ((NEG_INF, upper), *bounds[1:])
    return bounds


def _predecessor_boundary(version: Version) -> BoundaryVersion | None:
    """The boundary that ``version`` is the least version above, if there is one."""
    dev, post, pre = version.dev, version.post, version.pre
    if dev is None:
        return None
    candidate = None
    if pre is not None and dev == 0 and post is None:
        if pre[1] >= 1:
            candidate = BoundaryVersion(
                version.__replace__(pre=(pre[0], pre[1] - 1), dev=None),
                BoundaryKind.AFTER_POSTS,
            )
    elif dev >= 1:
        candidate = BoundaryVersion(version.__replace__(dev=dev - 1), _AFTER_LOCALS)
    elif post is not None:
        candidate = BoundaryVersion(
            version.__replace__(post=post - 1 if post else None, dev=None),
            _AFTER_LOCALS,
        )
    if candidate is not None and least_version_above(candidate) == version:
        return candidate
    return None


def _canonicalize(bounds: tuple[Interval, ...]) -> tuple[Interval, ...]:
    """One spelling per interval: ``[V`` and ``V)`` become the boundary just
    below V where V is the least version above one."""
    result: list[Interval] = []
    for lower, upper in bounds:
        if isinstance(lower.version, Version) and lower.inclusive:
            boundary = _predecessor_boundary(lower.version)
            if boundary is not None:
                lower = LowerBound(boundary, inclusive=False)
        if isinstance(upper.version, Version) and not upper.inclusive:
            boundary = _predecessor_boundary(upper.version)
            if boundary is not None:
                upper = UpperBound(boundary, inclusive=True)
        result.append((lower, upper))
    return tuple(result)


def _struct_admits(
    bounds: tuple[Interval, ...], admit_arbitrary: bool, parsed: Version | None
) -> bool:
    """Whether the intervals alone decide for a literal (None: not a version)."""
    if parsed is None:
        return admit_arbitrary and bounds == FULL_RANGE
    return matches_bounds_only(bounds, parsed)


def _interval_slice(
    versions: Sequence[Version], lower: LowerBound, upper: UpperBound
) -> tuple[int, int]:
    """Start and stop index of the sorted versions that lie in the interval."""
    opens, closes = lower._above, upper._below
    start = 0 if opens is None else bisect.bisect_left(versions, True, key=opens)
    if closes is None:
        return start, len(versions)
    return start, bisect.bisect_left(versions, True, key=lambda v: not closes(v))


def _format_intervals(intervals: Sequence[Interval]) -> str:
    def text(value: BoundaryVersion | Version) -> str:
        if isinstance(value, BoundaryVersion):
            return f"{value.version}[{value.kind.name}]"
        return str(value)

    return " | ".join(
        ("(-inf" if lower.version is None else "(["[lower.inclusive] + text(lower.version))
        + ", "
        + ("+inf)" if upper.version is None else text(upper.version) + ")]"[upper.inclusive])
        for lower, upper in intervals
    )


# to_specifier_set: the helpers below spell bounds, intervals and the gaps
# between intervals as specifier fragments, and return None for a shape that
# PEP 440 cannot express. keep_dev0 False spells without ".dev0" (so the
# specifiers opt no pre-release in), True keeps the ".dev0" versions.


def _is_dev0_version(version: Version) -> bool:
    return (
        version.dev == 0
        and version.pre is None
        and version.post is None
        and version.local is None
    )


def _clean_lower(version: Version) -> list[str] | None:
    """Spell the lower bound ``[version``, a ``.dev0``, without naming a dev release."""
    if version.dev != 0 or version.pre is not None or version.local is not None:
        return None
    post = version.post
    if post is not None:
        # [B.postK.dev0 is what >B.post(K-1) means
        if post < 1:
            return None
        return [f">{version.__replace__(post=post - 1, dev=None)}"]
    # [F.dev0 is where the prefix P just below F ends, so >=P,!=P.* starts there
    *head, last = trim_release(version.release)
    if last < 1:
        return None
    below = Version.from_parts(epoch=version.epoch, release=(*head, last - 1))
    if version.epoch == 0 and not any(below.release):
        # 0.* reaches down to the smallest version, so >=0 would add nothing
        return [f"!={below}.*"]
    return [f">={below}", f"!={below}.*"]


def _epoch_floor_lower(
    lower: LowerBound, upper: UpperBound
) -> tuple[Version, int, bool] | None:
    """For an interval that starts at the floor of a non-zero epoch E and ends
    inside ``==E!0.*``: (E!0, number of leading dev releases left out, whether
    the upper bound is the end of ``==E!0.*``)."""
    version = lower.version
    if isinstance(version, BoundaryVersion):
        if version.kind is not _AFTER_LOCALS:
            return None
        version = version.version
        if version.dev is None:
            return None
        excluded_devs = version.dev + 1
    elif version is not None and lower.inclusive and version.dev == 0:
        excluded_devs = 0
    else:
        return None
    if (
        version.epoch == 0
        or version.pre is not None
        or version.post is not None
        or version.local is not None
        or any(version.release)
    ):
        return None
    cap = UpperBound(
        Version.from_parts(epoch=version.epoch, release=(1,), dev=0), False
    )
    if upper > cap:
        return None
    family = Version.from_parts(epoch=version.epoch, release=(0,))
    return family, excluded_devs, upper == cap


def _dev_family_anchor(family: Version) -> list[str] | None:
    """Fragments that start a range at ``family``, a ``.dev0``, for a following
    run of ``!=`` on its first dev releases."""
    if family <= MIN_VERSION:
        return []
    clean = _clean_lower(family)
    if clean is None and family.pre is None and family.post == 0:
        base = family.__replace__(post=None, dev=None)
        return [f">={base}", f"!={base}"]
    return clean


def _encode_lower(lower: LowerBound, keep_dev0: bool) -> list[str] | None:
    version = lower.version
    if version is None:
        return []
    if isinstance(version, BoundaryVersion):
        inner = version.version
        if version.kind is BoundaryKind.AFTER_POSTS:
            return [f">{inner}"]
        if inner <= MIN_VERSION:
            return [f"!={inner}"]
        if not keep_dev0:
            if inner.dev is not None:
                family = inner.__replace__(dev=0)
                anchor = _dev_family_anchor(family)
                if anchor is not None:
                    if inner.dev + 1 > _MAX_EXCLUSION_RUN:
                        return None
                    return anchor + [
                        f"!={family.__replace__(dev=d)}" for d in range(inner.dev + 1)
                    ]
            else:
                clean = _clean_lower(least_version_above(version))
                if clean is not None:
                    return clean
        return [f">={inner}", f"!={inner}"]
    if not lower.inclusive:
        return None
    return (None if keep_dev0 else _clean_lower(version)) or [f">={version}"]


def _encode_upper(upper: UpperBound, keep_dev0: bool) -> list[str] | None:
    version = upper.version
    if version is None:
        return []
    if isinstance(version, BoundaryVersion):
        inner = version.version
        if version.kind is _AFTER_LOCALS:
            if (
                not keep_dev0
                and inner.pre is None
                and inner.post is not None
                and inner.dev is None
            ):
                return [f"<{inner.__replace__(post=inner.post + 1)}"]
            return [f"<={inner}"]
        successor = least_version_above(version)
        return None if successor is None else [f"<{successor}"]
    if upper.inclusive:
        return None
    if version.dev == 0 and version.pre is None and version.local is None:
        return [f"<{version if keep_dev0 else version.__replace__(dev=None)}"]
    return [f"<={version}", f"!={version}"]


def _detect_equal_wildcard(lower: LowerBound, upper: UpperBound) -> Version | None:
    """V where the interval is exactly ``==V.*``, that is ``[V.dev0, next(V).dev0)``."""
    low, high = lower.version, upper.version
    if not (
        isinstance(low, Version)
        and isinstance(high, Version)
        and lower.inclusive
        and not upper.inclusive
        and _is_dev0_version(low)
        and _is_dev0_version(high)
        and low.epoch == high.epoch
    ):
        return None
    low_release = trim_release(low.release)
    high_release = trim_release(high.release)
    width = max(len(low_release), len(high_release))
    low_release += (0,) * (width - len(low_release))
    high_release += (0,) * (width - len(high_release))
    # a wider span such as [3.8.dev0, 3.14.dev0) is no single wildcard
    if high_release != (*low_release[:-1], low_release[-1] + 1):
        return None
    return low.__replace__(release=low_release, dev=None)


def _encode_interval(
    lower: LowerBound, upper: UpperBound, keep_dev0: bool
) -> list[str] | None:
    low, high = lower.version, upper.version
    if isinstance(low, Version) and lower.inclusive and upper.inclusive:
        # [V+local, V+local], or [V, AFTER_LOCALS(V)] which is V with all its locals
        if isinstance(high, BoundaryVersion):
            point = high.kind is _AFTER_LOCALS and high.version == low
        else:
            point = low == high and low.local is not None
        if point:
            return [f"=={low}"]

    wildcard = _detect_equal_wildcard(lower, upper)
    if wildcard is not None:
        return [f"=={wildcard}.*"]

    # [E!0.dev0 has no >= spelling without dev0: it is ==E!0.*, trimmed by the upper
    floor = None if keep_dev0 else _epoch_floor_lower(lower, upper)
    if floor is not None:
        family, excluded_devs, upper_at_cap = floor
        if excluded_devs > _MAX_EXCLUSION_RUN:
            return None
        lower_parts: list[str] | None = [f"=={family}.*"] + [
            f"!={family.__replace__(dev=d)}" for d in range(excluded_devs)
        ]
        if upper_at_cap:
            return lower_parts
    else:
        lower_parts = _encode_lower(lower, keep_dev0)
        if lower_parts is None:
            return None
    upper_parts = _encode_upper(upper, keep_dev0)
    return None if upper_parts is None else lower_parts + upper_parts


def _detect_not_equal(
    left_upper: UpperBound, right_lower: LowerBound
) -> list[Version] | None:
    """The versions a chain of ``!=V`` leaves out, where the gap is such a chain."""
    first = left_upper.version
    if isinstance(first, BoundaryVersion):
        first = least_version_above(first)
    elif left_upper.inclusive:
        return None
    if first is None:
        return None

    resume = right_lower.version
    if not isinstance(resume, BoundaryVersion):
        if (
            resume is not None
            and not right_lower.inclusive
            and resume == first
            and first.local is not None
        ):
            return [first]
        return None
    if resume.kind is not _AFTER_LOCALS:
        return None
    # the right interval resumes just above ``last`` and its locals
    last = resume.version
    if first == last:
        return [first]

    # Several adjacent exclusions: right after ``first`` a run of dev releases
    # begins, and ``last`` has to be a later dev release of that same run.
    second = least_version_above(BoundaryVersion(first, _AFTER_LOCALS))
    if (
        second is not None
        and second.dev is not None
        and last.dev is not None
        and last.dev >= second.dev
        and last.__replace__(dev=second.dev) == second
    ):
        if last.dev - second.dev + 2 > _MAX_EXCLUSION_RUN:
            return None
        return [first] + [
            second.__replace__(dev=d) for d in range(second.dev, last.dev + 1)
        ]
    return None


def _decompose_dev0_gap(
    lower_trim: tuple[int, ...],
    upper_trim: tuple[int, ...],
    epoch: int,
    budget: int = _MAX_EXCLUSION_RUN,
) -> list[Version] | None:
    """Prefixes P whose ``P.*`` together cover ``[lower.dev0, upper.dev0)``, for
    the trimmed releases of both; None past ``budget`` prefixes or when lower
    is longer than what it shares with upper plus one."""
    diff = 0
    for mine, theirs in zip(lower_trim, upper_trim):
        if mine != theirs:
            break
        diff += 1
    if len(lower_trim) > diff + 1:
        return None
    common = lower_trim[:diff]
    start = lower_trim[diff] if len(lower_trim) > diff else 0
    stop = upper_trim[diff]
    if stop - start > budget:
        return None
    prefixes = [
        Version.from_parts(epoch=epoch, release=(*common, segment))
        for segment in range(start, stop)
    ]
    if len(upper_trim) > diff + 1:
        # Each level costs at least one, so a long release cannot recurse without end.
        deeper = _decompose_dev0_gap(
            (*common, stop), upper_trim, epoch, budget - max(stop - start, 1)
        )
        if deeper is None:
            return None
        prefixes += deeper
    return prefixes


def _encode_gap(left_upper: UpperBound, right_lower: LowerBound) -> list[str] | None:
    points = _detect_not_equal(left_upper, right_lower)
    if points is not None:
        return [f"!={point}" for point in points]

    # Otherwise the gap has to be whole families: it starts at a ``L.dev0)`` ...
    start = left_upper.version
    if (
        not isinstance(start, Version)
        or left_upper.inclusive
        or not _is_dev0_version(start)
    ):
        return None
    # ... and ends at ``[U.dev0``, or after the first dev releases of U, whose
    # ``!=`` count against the same budget as the wildcards.
    resume = right_lower.version
    dev_run = 0
    if isinstance(resume, BoundaryVersion):
        end = resume.version
        if (
            resume.kind is not _AFTER_LOCALS
            or right_lower.inclusive
            or end.dev is None
            or end.dev + 1 > _MAX_EXCLUSION_RUN
        ):
            return None
        dev_run = end.dev + 1
        end = end.__replace__(dev=0)
    elif resume is not None and right_lower.inclusive:
        end = resume
    else:
        return None
    if not _is_dev0_version(end) or start.epoch != end.epoch or start >= end:
        return None
    prefixes = _decompose_dev0_gap(
        trim_release(start.release),
        trim_release(end.release),
        start.epoch,
        _MAX_EXCLUSION_RUN - dev_run,
    )
    if prefixes is None:
        return None
    return [f"!={prefix}.*" for prefix in prefixes] + [
        f"!={end.__replace__(dev=d)}" for d in range(dev_run)
    ]


def _encode_gaps(bounds: Sequence[Interval]) -> list[str] | None:
    exclusions: list[str] = []
    for (_, end), (start, _) in zip(bounds, bounds[1:]):
        gap = _encode_gap(end, start)
        if gap is None:
            return None
        exclusions += gap
    return exclusions


def _tighten_no_prereleases(bounds: tuple[Interval, ...]) -> tuple[Interval, ...]:
    """``V)`` as ``V.dev0)`` at the top end: the same releases, and what ``<V`` means."""
    lower, upper = bounds[-1]
    version = upper.version
    if (
        isinstance(version, Version)
        and not upper.inclusive
        and not version.is_prerelease
        and version.local is None
    ):
        upper = UpperBound(version.__replace__(dev=0), inclusive=False)
        return (*bounds[:-1], (lower, upper))
    return bounds


class VersionRange:
    """An immutable set of versions: intervals, plus the ``===`` literals that
    are in (``_admit``) or out (``_reject``) whatever the intervals say."""

    __slots__ = (
        "_admit",
        "_admit_arbitrary",
        "_bounds",
        "_pre_region",
        "_prereleases_configured",
        "_reject",
    )

    _bounds: tuple[Interval, ...]
    # Matches strings that are no versions too; only has effect at full bounds.
    _admit_arbitrary: bool
    _admit: frozenset[str]
    _reject: frozenset[str]
    # Where pre-releases match although the policy is undecided (None).
    _pre_region: tuple[Interval, ...]
    _prereleases_configured: bool | None

    def __new__(cls, *args: object, **kwargs: object) -> VersionRange:
        raise TypeError(
            "cannot create 'VersionRange' instances directly; use "
            "SpecifierSet.to_range(), VersionRange.full(), VersionRange.empty(), "
            "VersionRange.singleton(), or VersionRange.from_bounds() instead"
        )

    @classmethod
    def _build(
        cls,
        bounds: tuple[Interval, ...],
        admit: frozenset[str] = frozenset(),
        reject: frozenset[str] = frozenset(),
        admit_arbitrary: bool = False,
        *,
        pre_region: tuple[Interval, ...] = (),
        prereleases_configured: bool | None = None,
    ) -> VersionRange:
        bounds = _canonicalize(bounds)

        # Drop the literals that the intervals already decide the same way; an
        # admitted pre-release stays while the policy is undecided, as naming it
        # is what lets it match.
        def needed(literal: str) -> bool:
            parsed = coerce_version(literal)
            return (
                parsed is not None
                and prereleases_configured is None
                and parsed.is_prerelease
            ) or not _struct_admits(bounds, admit_arbitrary, parsed)

        self = object.__new__(cls)
        self._bounds = bounds
        self._admit = frozenset(filter(needed, admit - reject))
        self._reject = frozenset(
            literal
            for literal in reject
            if _struct_admits(bounds, admit_arbitrary, coerce_version(literal))
        )
        self._admit_arbitrary = admit_arbitrary
        self._prereleases_configured = prereleases_configured
        self._pre_region = ()
        if prereleases_configured is None and pre_region:
            self._pre_region = tuple(
                intersect_ranges(_canonicalize(pre_region), bounds)
            )
        return self

    def _arbitrary_active(self) -> bool:
        return self._admit_arbitrary and self._bounds == FULL_RANGE

    def _is_plain(self) -> bool:
        """The intervals alone say what is in the range."""
        return not (
            self._admit
            or self._reject
            or self._admit_arbitrary
            or self._prereleases_configured is False
        )

    def _check_policy_compat(self, other: VersionRange) -> None:
        if not isinstance(other, VersionRange):
            raise TypeError(f"expected VersionRange, got {type(other).__name__}")
        if self._prereleases_configured != other._prereleases_configured:
            raise ValueError(
                "Cannot combine VersionRange operands with different pre-release "
                f"policies: {self._prereleases_configured!r} and "
                f"{other._prereleases_configured!r}"
            )

    def _merged_region(self, other: VersionRange) -> tuple[Interval, ...]:
        if not (self._pre_region and other._pre_region):
            return self._pre_region or other._pre_region
        return tuple(_union_ranges(self._pre_region, other._pre_region))

    def _with_policy(
        self, *, pre_region: tuple[Interval, ...], configured: bool | None
    ) -> VersionRange:
        return self._build(
            self._bounds,
            self._admit,
            self._reject,
            self._admit_arbitrary,
            pre_region=pre_region,
            prereleases_configured=configured,
        )

    @classmethod
    def empty(cls, *, prereleases: bool | None = None) -> VersionRange:
        return cls._build((), prereleases_configured=prereleases)

    @classmethod
    def full(
        cls, *, admit_arbitrary: bool = True, prereleases: bool | None = None
    ) -> VersionRange:
        return cls._build(
            FULL_RANGE,
            admit_arbitrary=admit_arbitrary,
            prereleases_configured=prereleases,
        )

    @classmethod
    def singleton(
        cls, version: Version | str, *, prereleases: bool | None = None
    ) -> VersionRange:
        return cls.from_bounds(version, version, prereleases=prereleases)

    @classmethod
    def from_bounds(
        cls,
        lower: Version | str | None = None,
        upper: Version | str | None = None,
        *,
        include_lower: bool = True,
        include_upper: bool = True,
        prereleases: bool | None = None,
    ) -> VersionRange:
        if lower is not None and not isinstance(lower, Version):
            lower = Version(lower)
        if upper is not None and not isinstance(upper, Version):
            upper = Version(upper)
        if (
            lower is not None
            and upper is not None
            and (lower > upper or (lower == upper and not (include_lower and include_upper)))
        ):
            return cls.empty(prereleases=prereleases)
        interval = (
            NEG_INF if lower is None else LowerBound(lower, include_lower),
            POS_INF if upper is None else UpperBound(upper, include_upper),
        )
        return cls._build(
            _canonical_floor((interval,)), prereleases_configured=prereleases
        )

    def _combine(
        self,
        other: VersionRange,
        bounds: tuple[Interval, ...],
        admit_arbitrary: bool,
        pre_region: tuple[Interval, ...],
        keep: Callable[[bool, bool], bool],
        other_admits: bool = True,
    ) -> VersionRange:
        """Result of a set operation: ``keep`` says from the membership in both
        operands whether a literal belongs to it."""
        admits: set[str] = set()
        rejects: set[str] = set()
        for literal in self._admit | self._reject | other._admit | other._reject:
            if not keep(self._matches_literal(literal), other._matches_literal(literal)):
                rejects.add(literal)
            elif (
                literal in self._admit
                or (other_admits and literal in other._admit)
                or not _struct_admits(bounds, admit_arbitrary, coerce_version(literal))
            ):
                admits.add(literal)
        return self._build(
            bounds,
            frozenset(admits),
            frozenset(rejects),
            admit_arbitrary,
            pre_region=pre_region,
            prereleases_configured=self._prereleases_configured,
        )

    def intersection(self, other: VersionRange) -> VersionRange:
        self._check_policy_compat(other)
        bounds = tuple(intersect_ranges(self._bounds, other._bounds))
        return self._combine(
            other,
            bounds,
            self._admit_arbitrary and other._admit_arbitrary and bool(bounds),
            self._merged_region(other),
            operator.and_,
        )

    def union(self, other: VersionRange) -> VersionRange:
        self._check_policy_compat(other)
        bounds = tuple(_union_ranges(self._bounds, other._bounds))
        if bounds:
            # an operand without intervals has nothing its flag could apply to
            arbitrary = (self._admit_arbitrary and bool(self._bounds)) or (
                other._admit_arbitrary and bool(other._bounds)
            )
        else:
            arbitrary = self._admit_arbitrary or other._admit_arbitrary
        return self._combine(
            other, bounds, arbitrary, self._merged_region(other), operator.or_
        )

    def complement(self) -> VersionRange:
        return self._build(
            tuple(_complement_ranges(self._bounds)),
            admit=self._reject,
            reject=self._admit,
            admit_arbitrary=self._admit_arbitrary,
            prereleases_configured=self._prereleases_configured,
        )

    def difference(self, other: VersionRange) -> VersionRange:
        self._check_policy_compat(other)
        if not other._bounds and not other._admit:
            return self
        bounds = tuple(_difference_ranges(self._bounds, other._bounds))
        return self._combine(
            other,
            bounds,
            self._admit_arbitrary and bounds == self._bounds,
            self._pre_region,
            lambda mine, theirs: mine and not theirs,
            other_admits=False,
        )

    def _matches_literal(self, literal: str) -> bool:
        if literal in self._reject:
            return False
        if literal in self._admit:
            return True
        parsed = coerce_version(literal)
        if parsed is None:
            return self._arbitrary_active()
        return matches_bounds_only(self._bounds, parsed)

    def __and__(self, other: object) -> VersionRange:
        if not isinstance(other, VersionRange):
            return NotImplemented
        return self.intersection(other)

    def __or__(self, other: object) -> VersionRange:
        if not isinstance(other, VersionRange):
            return NotImplemented
        return self.union(other)

    def __invert__(self) -> VersionRange:
        return self.complement()

    def __sub__(self, other: object) -> VersionRange:
        if not isinstance(other, VersionRange):
            return NotImplemented
        return self.difference(other)

    def is_subset(self, other: VersionRange) -> bool:
        self._check_policy_compat(other)
        if self._arbitrary_active() and not other._arbitrary_active():
            return False
        if self._is_plain() and other._is_plain():
            return next(_difference_ranges(self._bounds, other._bounds), None) is None
        return self.difference(other).is_empty

    def is_superset(self, other: VersionRange) -> bool:
        self._check_policy_compat(other)
        return other.is_subset(self)

    def is_disjoint(self, other: VersionRange) -> bool:
        self._check_policy_compat(other)
        if self._is_plain() and other._is_plain():
            return ranges_are_disjoint(self._bounds, other._bounds)
        return self.intersection(other).is_empty

    def relation(self, other: VersionRange) -> RangeRelation:
        if self is other:
            return RangeRelation.EMPTY if self.is_empty else RangeRelation.SUBSET
        self._check_policy_compat(other)
        if self._is_plain() and other._is_plain():
            if self._bounds == other._bounds:
                return RangeRelation.SUBSET if self._bounds else RangeRelation.EMPTY
            return _relate_bounds(self._bounds, other._bounds)
        subset = (
            not (self._arbitrary_active() and not other._arbitrary_active())
            and self.difference(other).is_empty
        )
        disjoint = self.intersection(other).is_empty
        if subset:
            return RangeRelation.EMPTY if disjoint else RangeRelation.SUBSET
        return RangeRelation.DISJOINT if disjoint else RangeRelation.OVERLAPPING

    def _same_releases(self, other: VersionRange) -> bool:
        return self.difference(other).is_empty and other.difference(self).is_empty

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
        key: Callable[[Any], Version | str] | None = None,
    ) -> Iterator[Any]:
        region: tuple[Interval, ...] = ()
        if prereleases is None:
            prereleases = self._prereleases_configured
            region = self._pre_region
        arbitrary_active = self._arbitrary_active()
        if self._admit or self._reject or arbitrary_active:
            return self._filter_with_admission(
                iterable, key, prereleases, arbitrary_active, region
            )
        if region and region == self._bounds:
            # every pre-release in the range is opted in
            return filter_by_ranges(self._bounds, iterable, key, True)
        return filter_by_ranges(self._bounds, iterable, key, prereleases, region)

    def _filter_with_admission(
        self,
        iterable: Iterable[Any],
        key: Callable[[Any], Version | str] | None,
        prereleases: bool | None,
        arbitrary_active: bool,
        region: tuple[Interval, ...],
    ) -> Iterator[Any]:
        # With prereleases None: what is no final release waits for the first
        # final one; strings that are no versions then come out before it,
        # pre-releases not at all. If no final release comes, all of it follows.
        held_back: list[Any] = []
        arbitrary: list[Any] = []
        found_final = False
        for item in iterable:
            raw: Version | str = item if key is None else key(item)
            by_literal = False
            if self._admit or self._reject:
                text = str(raw).lower()
                if text in self._reject:
                    continue
                by_literal = text in self._admit
            parsed = coerce_version(raw)
            if not by_literal:
                if parsed is None:
                    if not arbitrary_active:
                        continue
                elif not matches_bounds_only(self._bounds, parsed):
                    continue

            if prereleases is not None:
                if prereleases or parsed is None or not parsed.is_prerelease:
                    yield item
            elif parsed is None:
                if found_final:
                    yield item
                else:
                    arbitrary.append(item)
                    held_back.append(item)
            elif not parsed.is_prerelease:
                if not found_final:
                    yield from arbitrary
                    found_final = True
                yield item
            elif by_literal or (region and matches_bounds_only(region, parsed)):
                yield item
            elif not found_final:
                held_back.append(item)
        if not found_final:
            yield from held_back

    def snap_bounds(self, versions: Iterable[Version | str]) -> VersionRange:
        """Move each bound inwards to the nearest of ``versions`` in its interval;
        an interval that holds none of them stays as it is."""
        ordered = sorted(v if isinstance(v, Version) else Version(v) for v in versions)
        if not self._bounds:
            return self
        snapped: list[Interval] = []
        for lower, upper in self._bounds:
            start, stop = _interval_slice(ordered, lower, upper)
            if start < stop:
                if lower.version is not None:
                    lower = LowerBound(ordered[start], True)
                if upper.version is not None:
                    upper = UpperBound(ordered[stop - 1], True)
            snapped.append((lower, upper))
        return self._build(
            _canonical_floor(tuple(snapped)),
            self._admit,
            self._reject,
            self._admit_arbitrary,
            pre_region=self._pre_region,
            prereleases_configured=self._prereleases_configured,
        )

    @classmethod
    def _from_specifier_set(cls, specifier_set: SpecifierSet) -> VersionRange:
        def bounds_of(ranges: Iterable[Interval]) -> tuple[Interval, ...]:
            return _canonical_floor(tuple(ranges))

        if not specifier_set:
            result = cls.full()
        elif not specifier_set._has_arbitrary:
            result = cls._build(bounds_of(specifier_set._get_ranges()))
        else:
            result = cls.full()
            for spec in specifier_set:
                if spec.operator == "===":
                    operand = cls._build((), admit=frozenset({spec.version.lower()}))
                else:
                    operand = cls._build(bounds_of(spec._to_ranges()))
                result = result.intersection(operand)

        # A specifier that names a pre-release opts in the pre-releases it matches.
        region: list[Interval] = []
        if specifier_set._prereleases is None:
            for spec in specifier_set:
                if spec.operator != "===" and spec.prereleases:
                    region = _union_ranges(region, bounds_of(spec._to_ranges()))
        return result._with_policy(
            pre_region=tuple(region), configured=specifier_set._prereleases
        )

    def to_specifier_set(self) -> SpecifierSet | None:
        """The shortest specifier set that converts back to this range, None if
        there is none."""
        from .specifiers import InvalidSpecifier, SpecifierSet  # noqa: PLC0415

        configured = self._prereleases_configured
        if self._reject or (self._admit_arbitrary and self._bounds != FULL_RANGE):
            return None
        if self.is_empty:
            return SpecifierSet("<0", prereleases=configured)

        bases: list[str] = []
        if not self._bounds:
            if len(self._admit) != 1:
                return None
            bases = [f"==={next(iter(self._admit))}"]
        elif self._admit:
            return None
        elif self._bounds == FULL_RANGE:
            bases = ["" if self._admit_arbitrary else ">=0.dev0"]
        else:
            layouts = [self._bounds]
            if configured is False:
                tightened = _tighten_no_prereleases(self._bounds)
                if tightened != self._bounds:
                    layouts.append(tightened)
            for layout in layouts:
                exclusions = _encode_gaps(layout)
                if exclusions is None:
                    continue
                for keep_dev0 in (False, True):
                    outer = _encode_interval(layout[0][0], layout[-1][1], keep_dev0)
                    if outer is None:
                        continue
                    base = ",".join(outer + exclusions)
                    if base not in bases:
                        bases.append(base)

        # ">=0.dev0" changes no bound but opts every pre-release in.
        if configured is None and self._pre_region == self._bounds:
            bases = [
                candidate
                for base in bases
                for candidate in (base, f"{base},>=0.dev0" if base else ">=0.dev0")
            ]
        best: SpecifierSet | None = None
        best_key = (0, 0)
        for spec_str in bases:
            try:
                recovered = SpecifierSet(spec_str, prereleases=configured)
            except InvalidSpecifier:
                continue
            key = (len(recovered), len(str(recovered)))
            if best is not None and key >= best_key:
                continue
            candidate = recovered.to_range()
            if candidate == self or (
                configured is False and self._same_releases(candidate)
            ):
                best, best_key = recovered, key
        return best

    @property
    def is_empty(self) -> bool:
        if self._arbitrary_active():
            return False
        no_prereleases = self._prereleases_configured is False
        for literal in self._admit:
            parsed = coerce_version(literal) if no_prereleases else None
            if parsed is None or not parsed.is_prerelease:
                return False
        if not self._bounds:
            return True
        return no_prereleases and ranges_are_prerelease_only(self._bounds)

    def contains(
        self,
        item: Version | str,
        prereleases: bool | None = None,
        installed: bool | None = None,
    ) -> bool:
        """``installed`` says the item is already installed, which admits it
        even if it is a pre-release."""
        if not isinstance(item, (str, Version)):
            raise TypeError(
                "VersionRange.contains() expected str or Version, "
                f"got {type(item).__name__}"
            )
        parsed = coerce_version(item)
        if installed and parsed is not None and parsed.is_prerelease:
            prereleases = True
        if prereleases is None:
            prereleases = self._prereleases_configured

        if self._admit or self._reject:
            text = str(item).lower()
            if text in self._reject:
                return False
            if text in self._admit:
                literal = coerce_version(text)
                return not (
                    prereleases is False
                    and literal is not None
                    and literal.is_prerelease
                )
        if parsed is None:
            return self._arbitrary_active()
        if prereleases is False and parsed.is_prerelease:
            return False
        return matches_bounds_only(self._bounds, parsed)

    def __contains__(self, item: Version | str) -> bool:
        return self.contains(item)

    def _state(self) -> tuple[Any, ...]:
        return (
            self._bounds,
            self._admit,
            self._reject,
            self._admit_arbitrary,
            self._prereleases_configured,
            self._pre_region,
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, VersionRange):
            return NotImplemented
        return self._state() == other._state()

    def __hash__(self) -> int:
        return hash(self._state())

    def __repr__(self) -> str:
        parts = []
        if self._bounds:
            parts.append(_format_intervals(self._bounds))
        if self._admit:
            parts.append("{" + ", ".join(sorted(self._admit)) + "}")
        body = " | ".join(parts) or "(empty)"
        if self._reject:
            body += " \\ {" + ", ".join(sorted(self._reject)) + "}"
        tail = ""
        if self._admit_arbitrary:
            tail += " arbitrary"
        if self._prereleases_configured is not None:
            tail += f" pre={self._prereleases_configured}"
        if self._pre_region:
            tail += f" pre-region={_format_intervals(self._pre_region)!r}"
        return f"<{self.__class__.__name__} {body!r}{tail}>"
