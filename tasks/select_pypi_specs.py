# Writes specs_sample.txt: 500 random valid requires-python values from a PyPI dump.
# Get the dump with:
# curl -L
# https://github.com/pypi-data/pypi-json-data/releases/download/latest/pypi-data.sqlite.gz
# | gzip -d > pypi-data.sqlite

import random
import sqlite3

from packaging.specifiers import InvalidSpecifier, SpecifierSet


def valid_spec(v: str) -> bool:
    try:
        SpecifierSet(v)
    except InvalidSpecifier:
        return False
    return True


with sqlite3.connect("pypi-data.sqlite") as conn:
    TEST_ALL_SPECS = {
        spec
        for (spec,) in conn.execute("SELECT requires_python FROM projects")
        if spec and valid_spec(spec)
    }

specs = random.sample(list(TEST_ALL_SPECS), 500)
with open("specs_sample.txt", "w") as f:
    f.writelines(f"{v}\n" for v in specs)
