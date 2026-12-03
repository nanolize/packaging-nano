# ruff: noqa: INP001
"""Tests of the ``verify`` command of the program ``tasks/pickle_compat.py``.

The program is run the way a user runs it: as ``__main__`` with a command
line, and the tests assert what it prints and what it exits with.
"""

from __future__ import annotations

import pathlib
import pickle
import runpy
import sys
import tempfile
from typing import TYPE_CHECKING

import pytest

from packaging.markers import Marker
from packaging.specifiers import Specifier, SpecifierSet
from packaging.tags import Tag
from packaging.version import Version

if TYPE_CHECKING:
    from collections.abc import Iterator

SCRIPT = pathlib.Path(__file__).resolve().parents[3] / "tasks" / "pickle_compat.py"

PASSED = "All pickle verifications passed!\n"

# The number of objects the program keeps of each kind, in the order in
# which it checks the kinds.
COUNTS = {"version": 6, "marker": 3, "specifier": 7, "specifierset": 3, "tag": 3}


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


def heading(generated_with: str) -> str:
    return f"Verifying pickles generated with packaging=={generated_with}\n"


def run_program(*arguments: str) -> object:
    """Run the program as ``__main__`` and return what it exits with."""
    saved = sys.argv
    sys.argv = [str(SCRIPT), *arguments]
    try:
        with pytest.raises(SystemExit) as excinfo:
            runpy.run_path(str(SCRIPT), run_name="__main__")
    finally:
        sys.argv = saved
    return excinfo.value.code


@pytest.fixture
def workdir() -> Iterator[pathlib.Path]:
    with tempfile.TemporaryDirectory() as name:
        yield pathlib.Path(name)


def dump(
    directory: pathlib.Path,
    objects: dict[str, list[object]],
    generated_with: object = "25.0",
) -> str:
    """Write a pickle file in the layout of the program and return its path."""
    path = directory / "objects.pkl"
    with open(path, "wb") as f:
        pickle.dump({"generated_with": generated_with, "objects": objects}, f)
    return str(path)


def test_verify_accepts_pickle_of_the_expected_objects(
    workdir: pathlib.Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = dump(workdir, make_objects())

    assert run_program("verify", path) == 0

    captured = capsys.readouterr()
    assert captured.out == heading("25.0") + PASSED
    assert captured.err == ""


@pytest.mark.parametrize("generated_with", ["21.0", "26.4.dev0", "not a version", ""])
def test_verify_reports_the_release_recorded_in_the_file(
    workdir: pathlib.Path, capsys: pytest.CaptureFixture[str], generated_with: str
) -> None:
    path = dump(workdir, make_objects(), generated_with)

    assert run_program("verify", path) == 0

    captured = capsys.readouterr()
    assert captured.out == heading(generated_with) + PASSED
    assert captured.err == ""


@pytest.mark.parametrize(
    "arguments",
    [
        ["--version", "25.0", "{path}"],
        ["{path}", "--version", "25.0"],
        ["--version=25.0", "{path}"],
    ],
)
def test_verify_accepts_matching_version_option(
    workdir: pathlib.Path, capsys: pytest.CaptureFixture[str], arguments: list[str]
) -> None:
    path = dump(workdir, make_objects())

    code = run_program("verify", *[a.format(path=path) for a in arguments])

    assert code == 0
    captured = capsys.readouterr()
    assert captured.out == heading("25.0") + PASSED
    assert captured.err == ""


@pytest.mark.parametrize(
    ("generated_with", "expected_version"),
    [
        ("25.0", "26.0"),
        # The releases are compared as text, not as versions.
        ("25.0", "25.0.0"),
        ("25.0", "25"),
        ("25.0", "v25.0"),
        ("", "25.0"),
    ],
)
def test_verify_rejects_other_release_than_version_option(
    workdir: pathlib.Path,
    capsys: pytest.CaptureFixture[str],
    generated_with: str,
    expected_version: str,
) -> None:
    path = dump(workdir, make_objects(), generated_with)

    assert run_program("verify", "--version", expected_version, path) == 1

    captured = capsys.readouterr()
    assert captured.out == heading(generated_with)
    assert captured.err == (
        f"FAIL: generated_with ({generated_with}) != expected version "
        f"({expected_version})\n"
    )


def test_verify_checks_the_release_before_the_objects(
    workdir: pathlib.Path, capsys: pytest.CaptureFixture[str]
) -> None:
    objects = make_objects()
    objects["version"] = []
    path = dump(workdir, objects)

    assert run_program("verify", "--version", "26.0", path) == 1

    captured = capsys.readouterr()
    assert captured.out == heading("25.0")
    assert captured.err == "FAIL: generated_with (25.0) != expected version (26.0)\n"

    # With the release the file records, the objects are what fails.
    assert run_program("verify", "--version", "25.0", path) == 1

    captured = capsys.readouterr()
    assert captured.out == heading("25.0")
    assert captured.err == "FAIL: version list length mismatch (0 vs 6)\n"


@pytest.mark.parametrize("kind", list(COUNTS))
@pytest.mark.parametrize("change", ["empty", "one_less", "one_more"])
def test_verify_rejects_list_of_other_length(
    workdir: pathlib.Path,
    capsys: pytest.CaptureFixture[str],
    kind: str,
    change: str,
) -> None:
    objects = make_objects()
    expected = COUNTS[kind]
    if change == "empty":
        objects[kind] = []
    elif change == "one_less":
        objects[kind] = objects[kind][:-1]
    else:
        objects[kind] = [*objects[kind], objects[kind][0]]
    loaded = len(objects[kind])
    path = dump(workdir, objects)

    assert run_program("verify", path) == 1

    captured = capsys.readouterr()
    assert captured.out == heading("25.0")
    assert captured.err == (
        f"FAIL: {kind} list length mismatch ({loaded} vs {expected})\n"
    )


@pytest.mark.parametrize(
    ("kind", "index", "replacement", "message"),
    [
        ("version", 0, "1.2.3", "FAIL: version[0] is str, expected Version\n"),
        ("version", 5, None, "FAIL: version[5] is NoneType, expected Version\n"),
        (
            "marker",
            2,
            Version("1.0"),
            "FAIL: marker[2] is Version, expected Marker\n",
        ),
        (
            "specifier",
            6,
            SpecifierSet("<=2.0"),
            "FAIL: specifier[6] is SpecifierSet, expected Specifier\n",
        ),
        (
            "specifierset",
            1,
            Specifier(">=3.0"),
            "FAIL: specifierset[1] is Specifier, expected SpecifierSet\n",
        ),
        (
            "tag",
            1,
            ("py3", "none", "any"),
            "FAIL: tag[1] is tuple, expected Tag\n",
        ),
    ],
)
def test_verify_rejects_object_of_other_type(
    workdir: pathlib.Path,
    capsys: pytest.CaptureFixture[str],
    kind: str,
    index: int,
    replacement: object,
    message: str,
) -> None:
    objects = make_objects()
    objects[kind][index] = replacement
    path = dump(workdir, objects)

    assert run_program("verify", path) == 1

    captured = capsys.readouterr()
    assert captured.out == heading("25.0")
    assert captured.err == message


@pytest.mark.parametrize(
    ("kind", "index", "replacement"),
    [
        ("version", 0, Version("1.2.4")),
        ("version", 3, Version("2.0a2")),
        ("version", 5, Version("1.0.dev4")),
        ("marker", 0, Marker('python_version >= "3.9"')),
        ("marker", 2, Marker('extra == "docs"')),
        ("specifier", 2, Specifier("==1.3.*")),
        ("specifier", 4, Specifier("<=3.0")),
        ("specifierset", 0, SpecifierSet(">=1.0.0")),
        ("specifierset", 2, SpecifierSet(">=3.1")),
    ],
)
def test_verify_rejects_object_that_is_not_equal(
    workdir: pathlib.Path,
    capsys: pytest.CaptureFixture[str],
    kind: str,
    index: int,
    replacement: object,
) -> None:
    objects = make_objects()
    original = objects[kind][index]
    objects[kind][index] = replacement
    path = dump(workdir, objects)

    assert run_program("verify", path) == 1

    captured = capsys.readouterr()
    assert captured.out == heading("25.0")
    assert captured.err == f"FAIL: {kind}[{index}] {replacement!r} != {original!r}\n"


def test_verify_shows_unequal_objects_by_their_repr(
    workdir: pathlib.Path, capsys: pytest.CaptureFixture[str]
) -> None:
    objects = make_objects()
    objects["specifier"][1] = Specifier("~=2.4")
    path = dump(workdir, objects)

    assert run_program("verify", path) == 1

    captured = capsys.readouterr()
    assert captured.out == heading("25.0")
    assert captured.err == (
        "FAIL: specifier[1] <Specifier('~=2.4')> != <Specifier('~=2.3')>\n"
    )


def test_verify_rejects_tag_that_is_not_equal(
    workdir: pathlib.Path, capsys: pytest.CaptureFixture[str]
) -> None:
    objects = make_objects()
    objects["tag"][2] = Tag("cp311", "abi3", "manylinux_2_17_x86_64")
    path = dump(workdir, objects)

    assert run_program("verify", path) == 1

    captured = capsys.readouterr()
    assert captured.out == heading("25.0")
    # The repr of a tag is not the same in every run; the kind, the index and
    # the two tags are.
    assert captured.err.startswith("FAIL: tag[2] <cp311-abi3-manylinux_2_17_x86_64 ")
    assert " != <cp310-abi3-manylinux_2_17_x86_64 " in captured.err
    assert captured.err.endswith(">\n")
    assert captured.err.count("\n") == 1


def test_verify_rejects_objects_in_other_order(
    workdir: pathlib.Path, capsys: pytest.CaptureFixture[str]
) -> None:
    objects = make_objects()
    objects["version"].reverse()
    path = dump(workdir, objects)

    assert run_program("verify", path) == 1

    captured = capsys.readouterr()
    assert captured.out == heading("25.0")
    assert captured.err == (
        "FAIL: version[0] <Version('1.0.dev3')> != <Version('1.2.3')>\n"
    )


def test_verify_accepts_equal_objects_written_another_way(
    workdir: pathlib.Path, capsys: pytest.CaptureFixture[str]
) -> None:
    objects = make_objects()
    objects["version"] = [
        Version("1.2.3.0"),
        Version("1!2.3.4.alpha5-6.DEV7+ZZZ"),
        Version("v0.1"),
        Version("2.0.a.1"),
        Version("1.0-1"),
        Version("1.dev3"),
    ]
    objects["marker"][2] = Marker("extra=='test'")
    objects["specifier"][0] = Specifier(">=1.0")
    objects["specifierset"][0] = SpecifierSet("<2.0.0, >=1.0.0")
    objects["tag"][1] = Tag("PY3", "NONE", "ANY")
    path = dump(workdir, objects)

    assert run_program("verify", path) == 0

    captured = capsys.readouterr()
    assert captured.out == heading("25.0") + PASSED
    assert captured.err == ""


def test_verify_reports_only_the_first_failure(
    workdir: pathlib.Path, capsys: pytest.CaptureFixture[str]
) -> None:
    objects = make_objects()
    # Kinds are checked in the order version, marker, specifier,
    # specifierset, tag, and the objects of a kind in the order of the list.
    objects["tag"] = []
    objects["specifierset"][0] = "text"
    objects["specifier"][5] = Specifier(">1.1")
    objects["specifier"][3] = Specifier("!=2.0.1")
    path = dump(workdir, objects)

    assert run_program("verify", path) == 1
    captured = capsys.readouterr()
    assert captured.out == heading("25.0")
    assert captured.err == (
        "FAIL: specifier[3] <Specifier('!=2.0.1')> != <Specifier('!=2.0.0')>\n"
    )

    objects["specifier"][3] = Specifier("!=2.0.0")
    path = dump(workdir, objects)
    assert run_program("verify", path) == 1
    captured = capsys.readouterr()
    assert captured.out == heading("25.0")
    assert captured.err == (
        "FAIL: specifier[5] <Specifier('>1.1')> != <Specifier('>1.0')>\n"
    )

    objects["specifier"][5] = Specifier(">1.0")
    path = dump(workdir, objects)
    assert run_program("verify", path) == 1
    captured = capsys.readouterr()
    assert captured.out == heading("25.0")
    assert captured.err == "FAIL: specifierset[0] is str, expected SpecifierSet\n"

    objects["specifierset"][0] = SpecifierSet(">=1.0.0,<2.0.0")
    path = dump(workdir, objects)
    assert run_program("verify", path) == 1
    captured = capsys.readouterr()
    assert captured.out == heading("25.0")
    assert captured.err == "FAIL: tag list length mismatch (0 vs 3)\n"

    objects["tag"] = make_objects()["tag"]
    path = dump(workdir, objects)
    assert run_program("verify", path) == 0
    captured = capsys.readouterr()
    assert captured.out == heading("25.0") + PASSED
    assert captured.err == ""


def test_verify_checks_the_length_of_a_list_before_its_objects(
    workdir: pathlib.Path, capsys: pytest.CaptureFixture[str]
) -> None:
    objects = make_objects()
    objects["marker"] = ["text", *objects["marker"]]
    path = dump(workdir, objects)

    assert run_program("verify", path) == 1

    captured = capsys.readouterr()
    assert captured.out == heading("25.0")
    assert captured.err == "FAIL: marker list length mismatch (4 vs 3)\n"


def test_verify_ignores_kinds_it_does_not_know(
    workdir: pathlib.Path, capsys: pytest.CaptureFixture[str]
) -> None:
    objects = make_objects()
    objects["name"] = ["packaging", 1]
    path = dump(workdir, objects)

    assert run_program("verify", path) == 0

    captured = capsys.readouterr()
    assert captured.out == heading("25.0") + PASSED
    assert captured.err == ""


def test_verify_repeated_gives_the_same_and_leaves_the_file(
    workdir: pathlib.Path, capsys: pytest.CaptureFixture[str]
) -> None:
    good = dump(workdir, make_objects())
    content = pathlib.Path(good).read_bytes()

    for _ in range(2):
        assert run_program("verify", good) == 0
        captured = capsys.readouterr()
        assert captured.out == heading("25.0") + PASSED
        assert captured.err == ""

    # A failure in between changes nothing of a later run.
    assert run_program("verify", "--version", "1.0", good) == 1
    captured = capsys.readouterr()
    assert captured.out == heading("25.0")
    assert captured.err == "FAIL: generated_with (25.0) != expected version (1.0)\n"

    assert run_program("verify", good) == 0
    captured = capsys.readouterr()
    assert captured.out == heading("25.0") + PASSED
    assert captured.err == ""
    assert pathlib.Path(good).read_bytes() == content
    assert [p.name for p in workdir.iterdir()] == ["objects.pkl"]


def test_verify_of_missing_file_is_an_error(
    workdir: pathlib.Path, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = workdir / "missing.pkl"
    saved = sys.argv
    sys.argv = [str(SCRIPT), "verify", str(missing)]
    try:
        with pytest.raises(FileNotFoundError):
            runpy.run_path(str(SCRIPT), run_name="__main__")
    finally:
        sys.argv = saved

    captured = capsys.readouterr()
    assert captured.out == ""
    assert not missing.exists()


@pytest.mark.parametrize(
    "arguments",
    [
        [],
        ["check"],
        ["verify"],
        ["verify", "--version", "25.0"],
        ["verify", "--version"],
        ["verify", "one.pkl", "two.pkl"],
        ["verify", "--release", "25.0", "one.pkl"],
    ],
)
def test_command_line_that_cannot_be_parsed_exits_with_2(
    capsys: pytest.CaptureFixture[str], arguments: list[str]
) -> None:
    assert run_program(*arguments) == 2

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "usage:" in captured.err


def test_help_names_the_commands(capsys: pytest.CaptureFixture[str]) -> None:
    assert run_program("--help") == 0

    captured = capsys.readouterr()
    assert "usage:" in captured.out
    assert "write" in captured.out
    assert "verify" in captured.out
    assert captured.err == ""


def test_help_of_verify_names_its_arguments(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert run_program("verify", "--help") == 0

    captured = capsys.readouterr()
    assert "usage:" in captured.out
    assert "pickle_file" in captured.out
    assert "--version" in captured.out
    assert captured.err == ""
