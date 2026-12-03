# ruff: noqa: INP001
"""Tests of the ``write`` command of the program ``tasks/pickle_compat.py``.

``write`` records the release of ``packaging`` that is installed where it
runs. So that the tests do not depend on what is installed on the machine,
each of them puts the metadata of an installed ``packaging`` 99.0 in a
directory of its own and has that directory searched first.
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

INSTALLED = "99.0"

FILE_NAME = "packaging_99.0_pickles.pkl"

VERIFIED = (
    "Verifying pickles generated with packaging==99.0\n"
    "All pickle verifications passed!\n"
)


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
        with pytest.raises(SystemExit) as excinfo:
            runpy.run_path(str(SCRIPT), run_name="__main__")
    finally:
        sys.argv = saved
    return excinfo.value.code


def load(path: pathlib.Path) -> object:
    with open(path, "rb") as f:
        return pickle.load(f)  # noqa: S301


@pytest.fixture
def workdir(monkeypatch: pytest.MonkeyPatch) -> Iterator[pathlib.Path]:
    """Give an empty directory, with ``packaging`` 99.0 installed beside it."""
    with tempfile.TemporaryDirectory() as name:
        root = pathlib.Path(name)
        metadata = root / "site" / f"packaging-{INSTALLED}.dist-info"
        metadata.mkdir(parents=True)
        (metadata / "METADATA").write_text(
            f"Metadata-Version: 2.1\nName: packaging\nVersion: {INSTALLED}\n",
            encoding="utf-8",
            newline="\n",
        )
        monkeypatch.syspath_prepend(str(root / "site"))
        work = root / "work"
        work.mkdir()
        yield work


def test_write_creates_pickle_file_of_the_objects(
    workdir: pathlib.Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = workdir / FILE_NAME

    assert run_program("write", INSTALLED, str(workdir)) == 0

    captured = capsys.readouterr()
    assert captured.out == f"Wrote {path}\n"
    assert captured.err == ""
    assert [p.name for p in workdir.iterdir()] == [FILE_NAME]
    data = load(path)
    assert isinstance(data, dict)
    assert data == {"generated_with": "99.0", "objects": make_objects()}


def test_write_pickles_objects_of_the_packaging_classes(
    workdir: pathlib.Path,
) -> None:
    assert run_program("write", INSTALLED, str(workdir)) == 0

    data = load(workdir / FILE_NAME)
    assert isinstance(data, dict)
    assert sorted(data) == ["generated_with", "objects"]
    objects = data["objects"]
    assert sorted(objects) == ["marker", "specifier", "specifierset", "tag", "version"]
    classes = {
        "version": Version,
        "marker": Marker,
        "specifier": Specifier,
        "specifierset": SpecifierSet,
        "tag": Tag,
    }
    texts = {
        kind: [str(item) for item in items] for kind, items in make_objects().items()
    }
    for kind, cls in classes.items():
        assert isinstance(objects[kind], list)
        assert all(isinstance(item, cls) for item in objects[kind])
        assert [str(item) for item in objects[kind]] == texts[kind]


def test_write_creates_missing_output_directories(
    workdir: pathlib.Path, capsys: pytest.CaptureFixture[str]
) -> None:
    output = workdir / "one" / "two" / "three"
    path = output / FILE_NAME

    assert run_program("write", INSTALLED, str(output)) == 0

    captured = capsys.readouterr()
    assert captured.out == f"Wrote {path}\n"
    assert captured.err == ""
    assert [p.name for p in output.iterdir()] == [FILE_NAME]
    assert load(path) == {"generated_with": "99.0", "objects": make_objects()}


def test_write_without_output_directory_writes_in_the_current_one(
    workdir: pathlib.Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(workdir)

    assert run_program("write", INSTALLED) == 0

    captured = capsys.readouterr()
    assert captured.out == f"Wrote {FILE_NAME}\n"
    assert captured.err == ""
    assert [p.name for p in workdir.iterdir()] == [FILE_NAME]
    assert load(workdir / FILE_NAME) == {
        "generated_with": "99.0",
        "objects": make_objects(),
    }


def test_write_again_replaces_the_file(
    workdir: pathlib.Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = workdir / FILE_NAME
    path.write_bytes(b"not a pickle")
    other = workdir / "other.txt"
    other.write_bytes(b"kept")

    for _ in range(2):
        assert run_program("write", INSTALLED, str(workdir)) == 0
        captured = capsys.readouterr()
        assert captured.out == f"Wrote {path}\n"
        assert captured.err == ""
        assert load(path) == {"generated_with": "99.0", "objects": make_objects()}

    assert sorted(p.name for p in workdir.iterdir()) == ["other.txt", FILE_NAME]
    assert other.read_bytes() == b"kept"


@pytest.mark.parametrize(
    "requested",
    [
        "25.0",
        # The releases are compared as text, not as versions.
        "99.0.0",
        "99",
        "v99.0",
        "",
    ],
)
def test_write_refuses_release_that_is_not_installed(
    workdir: pathlib.Path, capsys: pytest.CaptureFixture[str], requested: str
) -> None:
    output = workdir / "out"

    code = run_program("write", requested, str(output))

    assert code == (
        f"Requested packaging=={requested} but the installed version is 99.0"
    )
    captured = capsys.readouterr()
    assert captured.out == ""
    assert not output.exists()
    assert list(workdir.iterdir()) == []


def test_write_after_refusal_still_writes(
    workdir: pathlib.Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = run_program("write", "25.0", str(workdir))
    assert code == "Requested packaging==25.0 but the installed version is 99.0"
    assert list(workdir.iterdir()) == []
    capsys.readouterr()

    assert run_program("write", INSTALLED, str(workdir)) == 0

    captured = capsys.readouterr()
    assert captured.out == f"Wrote {workdir / FILE_NAME}\n"
    assert [p.name for p in workdir.iterdir()] == [FILE_NAME]


def test_verify_accepts_what_write_wrote(
    workdir: pathlib.Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = workdir / FILE_NAME
    assert run_program("write", INSTALLED, str(workdir)) == 0
    capsys.readouterr()
    content = path.read_bytes()

    assert run_program("verify", str(path)) == 0
    captured = capsys.readouterr()
    assert captured.out == VERIFIED
    assert captured.err == ""

    assert run_program("verify", "--version", INSTALLED, str(path)) == 0
    captured = capsys.readouterr()
    assert captured.out == VERIFIED
    assert captured.err == ""

    assert run_program("verify", "--version", "98.0", str(path)) == 1
    captured = capsys.readouterr()
    assert captured.out == "Verifying pickles generated with packaging==99.0\n"
    assert captured.err == "FAIL: generated_with (99.0) != expected version (98.0)\n"

    assert path.read_bytes() == content


@pytest.mark.parametrize(
    "arguments",
    [
        ["write"],
        ["write", "99.0", "one", "two"],
        ["write", "--version", "99.0"],
    ],
)
def test_write_command_line_that_cannot_be_parsed_exits_with_2(
    workdir: pathlib.Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    arguments: list[str],
) -> None:
    monkeypatch.chdir(workdir)

    assert run_program(*arguments) == 2

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "usage:" in captured.err
    assert list(workdir.iterdir()) == []


def test_help_of_write_names_its_arguments(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert run_program("write", "--help") == 0

    captured = capsys.readouterr()
    assert "usage:" in captured.out
    assert "version" in captured.out
    assert "output_dir" in captured.out
    assert captured.err == ""
