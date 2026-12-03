# ruff: noqa: INP001
"""Scenarios of the program ``tasks/pickle_compat.py``.

Each function runs the program as ``__main__`` with one command line and
returns what it exits with; what the program prints is shown beside it.
"""

from __future__ import annotations

import os
import pathlib
import pickle
import runpy
import sys
from typing import TYPE_CHECKING

from packaging.markers import Marker
from packaging.specifiers import Specifier, SpecifierSet
from packaging.tags import Tag
from packaging.version import Version

if TYPE_CHECKING:
    from collections.abc import Mapping

SCRIPT = pathlib.Path(__file__).resolve().parents[3] / "tasks" / "pickle_compat.py"


def make_objects() -> dict[str, list[object]]:
    """Build the objects a pickle file of the program holds, by kind."""
    return {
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


def run_program(*arguments: str) -> object:
    """Run the program as ``__main__`` and return what it exits with."""
    saved = sys.argv
    sys.argv = [str(SCRIPT), *arguments]
    try:
        runpy.run_path(str(SCRIPT), run_name="__main__")
    except SystemExit as exc:
        return exc.code
    finally:
        sys.argv = saved
    return "the program did not exit"


def dump(
    directory: pathlib.Path,
    objects: Mapping[str, object],
    generated_with: object = "25.0",
) -> str:
    """Write a pickle file in the layout of the program and return its path."""
    path = directory / "objects.pkl"
    with open(path, "wb") as f:
        pickle.dump({"generated_with": generated_with, "objects": objects}, f)
    return str(path)


def run_installed(directory: pathlib.Path, *command_lines: list[str]) -> list[object]:
    """Run command lines in a directory where ``packaging`` 99.0 is installed.

    The metadata of that release lies in a directory that is searched first,
    and the command lines run with ``directory / "work"`` as the current one.
    """
    site = directory / "site"
    metadata = site / "packaging-99.0.dist-info"
    metadata.mkdir(parents=True)
    (metadata / "METADATA").write_text(
        "Metadata-Version: 2.1\nName: packaging\nVersion: 99.0\n",
        encoding="utf-8",
        newline="\n",
    )
    work = directory / "work"
    work.mkdir()
    before = os.getcwd()
    sys.path.insert(0, str(site))
    os.chdir(work)
    try:
        return [run_program(*command_line) for command_line in command_lines]
    finally:
        os.chdir(before)
        sys.path.remove(str(site))


def scenario_verify_generated_with_integer_25_and_version_option_25(
    tmp_path: pathlib.Path,
) -> object:
    path = dump(tmp_path, make_objects(), 25)
    return run_program("verify", "--version", "25", path)


def scenario_verify_generated_with_none_and_no_version_option(
    tmp_path: pathlib.Path,
) -> object:
    path = dump(tmp_path, make_objects(), None)
    return run_program("verify", path)


def scenario_verify_version_option_empty_string(tmp_path: pathlib.Path) -> object:
    path = dump(tmp_path, make_objects())
    return run_program("verify", "--version", "", path)


def scenario_verify_version_option_with_surrounding_spaces(
    tmp_path: pathlib.Path,
) -> object:
    path = dump(tmp_path, make_objects())
    return run_program("verify", "--version", " 25.0 ", path)


def scenario_verify_version_option_twice_last_one_matches(
    tmp_path: pathlib.Path,
) -> object:
    path = dump(tmp_path, make_objects())
    return run_program("verify", "--version", "24.0", path, "--version", "25.0")


def scenario_verify_version_option_twice_last_one_differs(
    tmp_path: pathlib.Path,
) -> object:
    path = dump(tmp_path, make_objects())
    return run_program("verify", "--version", "25.0", path, "--version", "24.0")


def scenario_verify_every_list_empty(tmp_path: pathlib.Path) -> object:
    objects: dict[str, list[object]] = {kind: [] for kind in make_objects()}
    return run_program("verify", dump(tmp_path, objects))


def scenario_verify_versions_pickled_as_their_strings(
    tmp_path: pathlib.Path,
) -> object:
    objects = make_objects()
    objects["version"] = [str(version) for version in objects["version"]]
    return run_program("verify", dump(tmp_path, objects))


def scenario_verify_true_in_place_of_last_tag(tmp_path: pathlib.Path) -> object:
    objects = make_objects()
    objects["tag"][2] = True
    return run_program("verify", dump(tmp_path, objects))


def scenario_verify_specifierset_in_place_of_first_specifier(
    tmp_path: pathlib.Path,
) -> object:
    objects = make_objects()
    objects["specifier"][0] = SpecifierSet(">=1.0.0")
    return run_program("verify", dump(tmp_path, objects))


def scenario_verify_post_release_and_dev_release_swapped(
    tmp_path: pathlib.Path,
) -> object:
    objects = make_objects()
    versions = objects["version"]
    versions[4], versions[5] = versions[5], versions[4]
    return run_program("verify", dump(tmp_path, objects))


def scenario_verify_version_with_other_local_segment(
    tmp_path: pathlib.Path,
) -> object:
    objects = make_objects()
    objects["version"][1] = Version("1!2.3.4a5.post6.dev7+zzy")
    return run_program("verify", dump(tmp_path, objects))


def scenario_verify_marker_with_operands_in_other_order(
    tmp_path: pathlib.Path,
) -> object:
    objects = make_objects()
    objects["marker"][1] = Marker('python_version >= "3.9" and os_name == "posix"')
    return run_program("verify", dump(tmp_path, objects))


def scenario_verify_marker_with_single_quotes_and_no_spaces(
    tmp_path: pathlib.Path,
) -> object:
    objects = make_objects()
    objects["marker"][0] = Marker("python_version>='3.8'")
    return run_program("verify", dump(tmp_path, objects))


def scenario_verify_wildcard_specifier_with_one_more_zero(
    tmp_path: pathlib.Path,
) -> object:
    objects = make_objects()
    objects["specifier"][2] = Specifier("==1.2.0.*")
    return run_program("verify", dump(tmp_path, objects))


def scenario_verify_specifier_with_trailing_zero_dropped(
    tmp_path: pathlib.Path,
) -> object:
    objects = make_objects()
    objects["specifier"][4] = Specifier("<3")
    return run_program("verify", dump(tmp_path, objects))


def scenario_verify_specifierset_with_prereleases_enabled(
    tmp_path: pathlib.Path,
) -> object:
    objects = make_objects()
    objects["specifierset"][2] = SpecifierSet(">=3.0", prereleases=True)
    return run_program("verify", dump(tmp_path, objects))


def scenario_verify_specifierset_with_one_specifier_missing(
    tmp_path: pathlib.Path,
) -> object:
    objects = make_objects()
    objects["specifierset"][1] = SpecifierSet("~=1.0")
    return run_program("verify", dump(tmp_path, objects))


def scenario_verify_same_file_three_times(tmp_path: pathlib.Path) -> object:
    path = dump(tmp_path, make_objects())
    return [run_program("verify", path) for _ in range(3)]


def scenario_verify_failing_file_then_corrected_file(
    tmp_path: pathlib.Path,
) -> object:
    objects = make_objects()
    objects["marker"] = objects["marker"][:2]
    first = run_program("verify", dump(tmp_path, objects))
    second = run_program("verify", dump(tmp_path, make_objects()))
    return [first, second]


def scenario_write_installed_release_then_verify_it(
    tmp_path: pathlib.Path,
) -> object:
    return run_installed(
        tmp_path,
        ["write", "99.0", "out"],
        ["verify", "--version", "99.0", "out/packaging_99.0_pickles.pkl"],
    )


def scenario_write_installed_release_without_output_directory(
    tmp_path: pathlib.Path,
) -> object:
    codes = run_installed(tmp_path, ["write", "99.0"])
    return [codes, sorted(p.name for p in (tmp_path / "work").iterdir())]


def scenario_write_release_26_0_where_99_0_is_installed(
    tmp_path: pathlib.Path,
) -> object:
    codes = run_installed(tmp_path, ["write", "26.0", "out"])
    return [codes, sorted(p.name for p in (tmp_path / "work").iterdir())]


def scenario_write_release_99_0_0_where_99_0_is_installed(
    tmp_path: pathlib.Path,
) -> object:
    return run_installed(tmp_path, ["write", "99.0.0", "out"])


def scenario_write_twice_into_the_same_directory(tmp_path: pathlib.Path) -> object:
    codes = run_installed(
        tmp_path,
        ["write", "99.0", "out"],
        ["write", "99.0", "out"],
        ["verify", "out/packaging_99.0_pickles.pkl"],
    )
    return [codes, sorted(p.name for p in (tmp_path / "work" / "out").iterdir())]


def scenario_write_refused_then_written_then_verified_as_other_release(
    tmp_path: pathlib.Path,
) -> object:
    return run_installed(
        tmp_path,
        ["write", "98.0", "out"],
        ["write", "99.0", "out"],
        ["verify", "--version", "98.0", "out/packaging_99.0_pickles.pkl"],
    )
