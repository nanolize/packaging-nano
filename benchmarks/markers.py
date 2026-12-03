from __future__ import annotations

from pathlib import Path

# asv also runs this file on commits whose markers module has no prepare_environment.
import packaging.markers
from packaging.markers import Marker

from . import add_attributes

SAMPLE = Path(__file__).parent.resolve() / "dist_sample.txt"


class TimeMarkerSuite:
    rounds = 4

    def setup(self) -> None:
        with SAMPLE.open() as f:
            self.marker_strs = [
                line.split(";")[1].strip() for line in f if ";" in line
            ]
        self.cold_markers = [Marker(m) for m in self.marker_strs]
        self.markers = [Marker(m) for m in self.marker_strs]
        for marker in self.markers:
            hash(marker)  # fills the string cache that str and hash reuse
        self.env = {
            "python_version": "3.12",
            "sys_platform": "linux",
            "platform_machine": "x86_64",
            "extra": "",
        }
        prepare = getattr(packaging.markers, "prepare_environment", None)
        self.prepared_environment = prepare(self.env) if prepare else None

    @add_attributes(pretty_name="Marker constructor")
    def time_constructor(self) -> None:
        for m in self.marker_strs:
            Marker(m)

    @add_attributes(pretty_name="Marker evaluate")
    def time_evaluate(self) -> None:
        for m in self.markers:
            m.evaluate(self.env)

    @add_attributes(pretty_name="Marker str")
    def time_str(self) -> None:
        for m in self.markers:
            str(m)

    @add_attributes(pretty_name="Marker hash")
    def time_hash(self) -> None:
        for m in self.markers:
            hash(m)

    @add_attributes(pretty_name="Marker str (cold cache)", number=1)
    def time_first_str(self) -> None:
        for m in self.cold_markers:
            str(m)

    @add_attributes(pretty_name="Marker batch evaluate")
    def time_evaluate_many(self) -> None:
        if self.prepared_environment is None:
            self.time_evaluate()
        else:
            for m in self.markers:
                m.evaluate_prepared(self.prepared_environment)
