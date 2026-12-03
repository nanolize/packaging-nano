from __future__ import annotations

from pathlib import Path

from packaging.requirements import Requirement

from . import add_attributes

SAMPLE = Path(__file__).parent.resolve() / "dist_sample.txt"


class TimeRequirementSuite:
    rounds = 4

    def setup(self) -> None:
        with SAMPLE.open() as f:
            self.req_strs = [line.strip() for line in f]

    @add_attributes(pretty_name="Requirement constructor")
    def time_constructor(self) -> None:
        for r in self.req_strs:
            Requirement(r)
