# Writes version_sample.txt: versions from a PyPI dump, sampled per kind roughly
# as on PyPI in 2025, with the rare kinds over-represented.
# Get the dump with:
# curl -L
# https://github.com/pypi-data/pypi-json-data/releases/download/latest/pypi-data.sqlite.gz
# | gzip -d > pypi-data.sqlite
from __future__ import annotations

import random
import sqlite3

from packaging.version import InvalidVersion, Version

SAMPLE_SIZES = {
    "release": 1000,
    "pre": 100,
    "dev": 80,
    "post": 60,
    "invalid": 40,
    "epoch": 20,
    "local": 5,
}


def classify(v: str) -> str:
    try:
        ver = Version(v)
    except InvalidVersion:
        return "invalid"
    if ver.epoch != 0:
        return "epoch"
    for kind in ("local", "pre", "post", "dev"):
        if getattr(ver, kind) is not None:
            return kind
    return "release"


totals: dict[str, list[str]] = {}
with sqlite3.connect("pypi-data.sqlite") as conn:
    for (version,) in conn.execute("SELECT version FROM projects"):
        totals.setdefault(classify(version), []).append(version)

VERSIONS = [
    version
    for kind, size in SAMPLE_SIZES.items()
    for version in random.sample(totals[kind], size)
]

with open("version_sample.txt", "w") as f:
    f.writelines(f"{v}\n" for v in VERSIONS)
