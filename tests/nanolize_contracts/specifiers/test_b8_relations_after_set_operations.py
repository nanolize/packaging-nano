# This file is dual licensed under the terms of the Apache License, Version
# 2.0, and the BSD License. See the LICENSE file in the root of this repository
# for complete details.

"""Stands for a property test of tests/property/test_ranges_set_relations.py.

The test is test_relations_match_algebra_after_set_operations.

``is_disjoint`` and ``relation`` are pinned to their set-algebra definitions
(``is_disjoint`` to ``(a & b).is_empty`` and ``is_subset`` to
``(a & ~b).is_empty``) over unions of several specifier sets, so that the
walks run over multiple intervals.

The strategies are the ones of tests/property/strategies.py that the original
draws from, copied as they stand there. The original's check of the private
interval list of each operand is left out: it reads internal state.
"""

from __future__ import annotations

import atexit
import tempfile

from hypothesis import configuration, given, settings
from hypothesis import strategies as st

from packaging.ranges import VersionRange
from packaging.specifiers import SpecifierSet
from packaging.version import Version

# Hypothesis keeps a cache of its own below its home directory, which is a
# directory of the working directory unless it is told another one: give it a
# temporary one, removed when the run ends, so that the run writes no file there.
HYPOTHESIS_HOME = tempfile.TemporaryDirectory()
atexit.register(HYPOTHESIS_HOME.cleanup)
configuration.set_hypothesis_home_dir(HYPOTHESIS_HOME.name)

# The original's settings (max_examples=300, deadline=None). The examples are
# derived from the test alone and no example database is kept, so that every
# run draws the same inputs and writes no file.
SETTINGS = settings(
    max_examples=300, deadline=None, derandomize=True, database=None
)

small_ints = st.integers(min_value=0, max_value=20)
pre_tags = st.sampled_from(["a", "b", "rc"])

local_numeric = st.integers(min_value=0, max_value=100).map(str)
local_text = st.sampled_from(["abc", "ubuntu", "local", "patch", "dev"])
local_segment = st.one_of(local_numeric, local_text)
local_labels = st.lists(local_segment, min_size=1, max_size=3).map(".".join)


@st.composite
def pep440_versions(
    draw: st.DrawFn,
    *,
    include_local: bool = True,
    min_segments: int = 1,
    epoch: int | None = None,
) -> Version:
    """Generate a random PEP 440 version."""
    if epoch is None:
        epoch = draw(st.sampled_from([None, 0, 1, 2, 3]))
    num_segments = draw(st.integers(min_value=min_segments, max_value=4))
    release = tuple(draw(small_ints) for _ in range(num_segments))

    pre = None
    if draw(st.booleans()):
        pre = (draw(pre_tags), draw(small_ints))

    post: int | None = None
    if draw(st.booleans()):
        post = draw(small_ints)

    dev: int | None = None
    if draw(st.booleans()):
        dev = draw(small_ints)

    local: str | None = None
    if include_local and draw(st.booleans()):
        local = draw(local_labels)

    parts: list[str] = []
    if epoch is not None and epoch != 0:
        parts.append(f"{epoch}!")
    parts.append(".".join(str(s) for s in release))
    if pre is not None:
        parts.append(f"{pre[0]}{pre[1]}")
    if post is not None:
        parts.append(f".post{post}")
    if dev is not None:
        parts.append(f".dev{dev}")
    if local is not None:
        parts.append(f"+{local}")

    return Version("".join(parts))


@st.composite
def release_versions(
    draw: st.DrawFn, *, min_segments: int = 1, allow_epoch: bool = False
) -> Version:
    """Generate a final release version (no pre/post/dev/local).

    With ``allow_epoch=True`` the release may carry a non-zero epoch, so a
    zero release becomes a non-zero-epoch zero family (e.g. ``1!0``).
    """
    num_segments = draw(st.integers(min_value=min_segments, max_value=4))
    release = tuple(draw(small_ints) for _ in range(num_segments))
    epoch = draw(st.sampled_from([None, 1, 2])) if allow_epoch else None
    prefix = f"{epoch}!" if epoch else ""
    return Version(prefix + ".".join(str(s) for s in release))


@st.composite
def multi_segment_versions(draw: st.DrawFn) -> Version:
    """Generate a version with at least 2 release segments (for ~=)."""
    v: Version = draw(pep440_versions(include_local=False, min_segments=2))
    return v


ordered_ops = st.sampled_from([">=", "<=", ">", "<"])
equality_ops = st.sampled_from(["==", "!="])


@st.composite
def pep440_specifier_strings(
    draw: st.DrawFn,
    *,
    include_arbitrary: bool = False,
) -> str:
    """One specifier string covering the full PEP 440 surface.

    Includes pre/post/dev/local-bearing RHS versions, epochs, multi-
    segment release tuples, ``==V.*`` / ``!=V.*`` wildcards, and
    optionally ``===L``.
    """
    shape = draw(st.sampled_from(["ordered", "equality", "wildcard", "compatible"]))
    if include_arbitrary and draw(st.booleans()):
        shape = "arbitrary"

    if shape == "ordered":
        # ``>= <= > <`` reject ``+local`` on the RHS.
        return f"{draw(ordered_ops)}{draw(pep440_versions(include_local=False))}"

    if shape == "equality":
        return f"{draw(equality_ops)}{draw(pep440_versions())}"

    if shape == "wildcard":
        # ``==V.*`` / ``!=V.*`` take a release-only RHS; epochs reach the
        # epoch-zero family floor (``==1!0.*``).
        return f"{draw(equality_ops)}{draw(release_versions(allow_epoch=True))}.*"

    if shape == "compatible":
        return f"~={draw(multi_segment_versions())}"

    # ``===L`` with a parseable literal.
    return f"==={draw(pep440_versions())}"


@st.composite
def rich_specifier_sets(
    draw: st.DrawFn,
    *,
    include_arbitrary: bool = False,
    vary_prereleases: bool = False,
) -> SpecifierSet:
    """1-3 specifiers from :func:`pep440_specifier_strings`, joined.

    With ``vary_prereleases=True`` the configured pre-release policy is drawn
    from ``(None, True, False)``; otherwise it is left as ``None`` (autodetect).
    """
    num = draw(st.integers(min_value=1, max_value=3))
    parts = [
        draw(pep440_specifier_strings(include_arbitrary=include_arbitrary))
        for _ in range(num)
    ]
    prereleases = (
        draw(st.sampled_from([None, True, False])) if vary_prereleases else None
    )
    return SpecifierSet(",".join(parts), prereleases=prereleases)


def union_all(spec_sets: list[SpecifierSet]) -> VersionRange:
    """The range accepting any version any of *spec_sets* accepts."""
    result = spec_sets[0].to_range()
    for spec_set in spec_sets[1:]:
        result = result | spec_set.to_range()
    return result


@given(
    a=st.lists(rich_specifier_sets(), min_size=2, max_size=4),
    b=st.lists(rich_specifier_sets(), min_size=2, max_size=4),
)
@SETTINGS
def test_relations_match_algebra_after_set_operations(
    a: list[SpecifierSet], b: list[SpecifierSet]
) -> None:
    """Union several ranges to exercise walks over multiple intervals."""
    ra, rb = union_all(a), union_all(b)
    operands = (ra, rb, ~ra, ra | rb, ra & rb, ra - rb)
    for operand in operands:
        for other in operands:
            assert operand.is_disjoint(other) == (operand & other).is_empty
            relation = operand.relation(other)
            assert relation.is_disjoint == (operand & other).is_empty
            assert relation.is_subset == (operand & ~other).is_empty
