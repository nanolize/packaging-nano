from __future__ import annotations

from pathlib import Path

from packaging.version import InvalidVersion, Version

from . import add_attributes

SAMPLE = Path(__file__).parent.resolve() / "version_sample.txt"


def valid_version(v: str) -> Version | None:
    try:
        return Version(v)
    except InvalidVersion:
        return None


class TimeVersionSuite:
    rounds = 4

    def setup(self) -> None:
        with SAMPLE.open() as f:
            self.versions = [v.strip() for v in f]
        self.valid_versions = [v for v in self.versions if valid_version(v)]
        self.version_objects_cold = [Version(v) for v in self.valid_versions]
        self.version_objects_warm = [Version(v) for v in self.valid_versions]
        for v in self.version_objects_warm:
            hash(v)  # computes and caches the comparison key

    @add_attributes(pretty_name="Version constructor")
    def time_constructor(self) -> None:
        for v in self.versions:
            try:
                Version(v)
            except InvalidVersion:  # noqa: PERF203
                pass

    @add_attributes(pretty_name="Version hash (cold cache)", number=1)
    def time_hash(self) -> None:
        for v in self.version_objects_cold:
            hash(v)

    @add_attributes(pretty_name="Version hash (warm cache)")
    def time_hash_warm(self) -> None:
        for v in self.version_objects_warm:
            hash(v)

    @add_attributes(pretty_name="Version __str__")
    def time_str(self) -> None:
        for v in self.version_objects_cold:
            str(v)

    @add_attributes(pretty_name="Version sorting (cold cache)", number=1)
    def time_sort_cold(self) -> None:
        sorted(self.version_objects_cold)

    @add_attributes(pretty_name="Version sorting (warm cache)")
    def time_sort_warm(self) -> None:
        sorted(self.version_objects_warm)
