# This file is dual licensed under the terms of the Apache License, Version
# 2.0, and the BSD License. See the LICENSE file in the root of this repository
# for complete details.

"""Generate or verify pickle files with packaging objects for cross-version testing.

Usage:
    python tasks/pickle_compat.py write <version> <output_dir>
    python tasks/pickle_compat.py verify [--version <version>] <pickle_file>

The ``write`` command generates a pickle file using the *currently installed*
release of ``packaging``.  ``<version>`` is recorded as metadata in the file
(e.g. ``25.0``) so that ``verify`` can report what release created the pickle.

The ``verify`` command loads a pickle and checks that every object:

* has the expected type,
* compares equal to a freshly constructed counterpart, and
* round-trips through ``pickle.dumps`` / ``pickle.loads``.

When ``--version`` is supplied, ``verify`` also checks that the pickle was
generated with that release of ``packaging``.
"""

from __future__ import annotations

import argparse
import importlib.metadata
import pathlib
import pickle
import sys
from typing import Any

from packaging.markers import Marker
from packaging.specifiers import Specifier, SpecifierSet
from packaging.tags import Tag
from packaging.version import Version

# Every list holds objects of one type, which verify requires of the loaded ones.
_OBJECTS: dict[str, list[Any]] = {
    "version": [
        Version("1.2.3"),
        Version("1!2.3.4a5.post6.dev7+zzz"),
        Version("0.1.0"),
        Version("2.0a1"),
        Version("1.0.post1"),
        Version("1.0.dev3"),
    ],
    "marker": [
        Marker('python_version >= "3.8"'),
        Marker('os_name == "posix" and python_version >= "3.9"'),
        Marker('extra == "test"'),
    ],
    "specifier": [
        Specifier(">=1.0.0"),
        Specifier("~=2.3"),
        Specifier("==1.2.*"),
        Specifier("!=2.0.0"),
        Specifier("<3.0"),
        Specifier(">1.0"),
        Specifier("<=2.0"),
    ],
    "specifierset": [
        SpecifierSet(">=1.0.0,<2.0.0"),
        SpecifierSet("~=1.0,!=1.0.1"),
        SpecifierSet(">=3.0"),
    ],
    "tag": [
        Tag("cp39", "cp39", "linux_x86_64"),
        Tag("py3", "none", "any"),
        Tag("cp310", "abi3", "manylinux_2_17_x86_64"),
    ],
}


def write(version: str, output_dir: pathlib.Path) -> pathlib.Path:
    installed = importlib.metadata.version("packaging")
    if version != installed:
        raise SystemExit(
            f"Requested packaging=={version} but the installed version is {installed}"
        )
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"packaging_{version}_pickles.pkl"
    with open(path, "wb") as f:
        pickle.dump({"generated_with": version, "objects": _OBJECTS}, f)
    return path


def _mismatch(data: dict[str, Any], expected_version: str | None) -> str | None:
    generated_with = data["generated_with"]
    if expected_version is not None and generated_with != expected_version:
        return (
            f"generated_with ({generated_with}) != expected version "
            f"({expected_version})"
        )
    for kind, expected_list in _OBJECTS.items():
        loaded_list = data["objects"][kind]
        if len(loaded_list) != len(expected_list):
            return (
                f"{kind} list length mismatch "
                f"({len(loaded_list)} vs {len(expected_list)})"
            )
        for i, (loaded, expected) in enumerate(zip(loaded_list, expected_list)):
            if type(loaded) is not type(expected):
                return (
                    f"{kind}[{i}] is {type(loaded).__name__}, "
                    f"expected {type(expected).__name__}"
                )
            if loaded != expected:
                return f"{kind}[{i}] {loaded!r} != {expected!r}"
            if pickle.loads(pickle.dumps(loaded)) != expected:  # noqa: S301
                return f"{kind}[{i}] does not round-trip correctly"
    return None


def verify(path: pathlib.Path, expected_version: str | None = None) -> int:
    """Return 0 when the pickle file holds the expected objects, else 1."""
    with open(path, "rb") as f:
        data: dict[str, Any] = pickle.load(f)  # noqa: S301
    print(f"Verifying pickles generated with packaging=={data['generated_with']}")
    failure = _mismatch(data, expected_version)
    if failure:
        print(f"FAIL: {failure}", file=sys.stderr)
        return 1
    print("All pickle verifications passed!")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    write_parser = subparsers.add_parser("write", help="Generate a pickle file")
    write_parser.add_argument(
        "version", help="packaging version generating the pickles"
    )
    write_parser.add_argument(
        "output_dir", type=pathlib.Path, default=pathlib.Path("."), nargs="?"
    )

    verify_parser = subparsers.add_parser("verify", help="Verify a pickle file")
    verify_parser.add_argument(
        "pickle_file", type=pathlib.Path, help="path to the pickle file"
    )
    verify_parser.add_argument(
        "--version", dest="expected_version", help="expected packaging version"
    )

    args = parser.parse_args()
    if args.command == "verify":
        return verify(args.pickle_file, args.expected_version)
    print(f"Wrote {write(args.version, args.output_dir)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
