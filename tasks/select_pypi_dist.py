# Writes dist_sample.txt: 500 random valid requirements from a PyPI dump.
# Get the dump with:
# curl -L
# https://github.com/pypi-data/pypi-json-data/releases/download/latest/pypi-data.sqlite.gz
# | gzip -d > pypi-data.sqlite

import json
import random
import sqlite3

from packaging.requirements import InvalidRequirement, Requirement


def valid_requirement(req: str) -> bool:
    try:
        Requirement(req)
    except InvalidRequirement:
        return False
    return True


with sqlite3.connect("pypi-data.sqlite") as conn:
    ALL_DIST = {
        req
        for (requires_dist,) in conn.execute("SELECT requires_dist FROM projects")
        for req in json.loads(requires_dist) or ()
    }

dist = random.sample([req for req in ALL_DIST if valid_requirement(req)], 500)
with open("dist_sample.txt", "w") as f:
    f.writelines(f"{v}\n" for v in dist)
