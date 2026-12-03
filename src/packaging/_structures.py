# This file is dual licensed under the terms of the Apache License, Version
# 2.0, and the BSD License. See the LICENSE file in the root of this repository
# for complete details.

# Only here so pickles of Version made before 26.1, which name these classes, still load.
from __future__ import annotations


class InfinityType:
    def __repr__(self) -> str:
        return "Infinity"


class NegativeInfinityType:
    def __repr__(self) -> str:
        return "-Infinity"


Infinity = InfinityType()
NegativeInfinity = NegativeInfinityType()
