"""Run the ``packaging._musllinux`` program against hand-made executables.

The program reports the musl version of ``sys.executable`` and the musllinux
tags that follow from it.  Every test points ``sys.executable`` at a tiny ELF
file written into a temporary directory, whose ``PT_INTERP`` entry names a
stand-in loader: a shell script that prints to standard error what a musl
loader prints.  The platform is fixed through ``_PYTHON_HOST_PLATFORM``, which
``sysconfig.get_platform()`` reads, so nothing depends on the machine.
"""

from __future__ import annotations

import contextlib
import io
import os
import re
import runpy
import shlex
import struct
import sys
import tempfile
import typing
import warnings

import pytest

if typing.TYPE_CHECKING:
    from collections.abc import Iterator

PROGRAM = "packaging._musllinux"
PLATFORM_VARIABLE = "_PYTHON_HOST_PLATFORM"
PT_LOAD = 1
PT_INTERP = 3

MUSL_X86_64 = "musl libc (x86_64)\nVersion 1.2.2\nDynamic Program Loader\n"


def make_elf(interpreter: str | None, *, bits: int = 64, little: bool = True) -> bytes:
    """Build an ELF image with a ``PT_LOAD`` entry and, if asked, ``PT_INTERP``."""
    order = "<" if little else ">"
    ident = b"\x7fELF" + bytes([1 if bits == 32 else 2, 1 if little else 2, 1, 0])
    ident += b"\0" * 8
    header_format = order + ("HHIIIIIHHHHHH" if bits == 32 else "HHIQQQIHHHHHH")
    entry_format = order + ("IIIIIIII" if bits == 32 else "IIQQQQQQ")
    header_size = len(ident) + struct.calcsize(header_format)
    entry_size = struct.calcsize(entry_format)
    count = 1 if interpreter is None else 2
    data = b"" if interpreter is None else os.fsencode(interpreter) + b"\0"
    data_offset = header_size + entry_size * count

    def entry(kind: int, offset: int, size: int) -> bytes:
        if bits == 32:
            return struct.pack(entry_format, kind, offset, 0, 0, size, size, 4, 1)
        return struct.pack(entry_format, kind, 4, offset, 0, 0, size, size, 1)

    fields = (3, 62, 1, 0, header_size, 0, 0, header_size, entry_size, count, 0, 0, 0)
    header = struct.pack(header_format, *fields)
    entries = entry(PT_LOAD, 0, data_offset)
    if interpreter is not None:
        entries += entry(PT_INTERP, data_offset, len(data))
    return ident + header + entries + data


def write_bytes(path: str, content: bytes) -> str:
    with open(path, "wb") as f:
        f.write(content)
    return path


def write_loader(path: str, output: str, status: int = 1) -> str:
    """Write a script that prints ``output`` to standard error, like a loader."""
    script = f"#!/bin/sh\nprintf '%s' {shlex.quote(output)} >&2\nexit {status}\n"
    write_bytes(path, script.encode("utf-8"))
    os.chmod(path, 0o700)
    return path


def write_musl_executable(
    directory: str, output: str, *, bits: int = 64, little: bool = True
) -> str:
    """Write an executable whose loader, named like musl's, prints ``output``."""
    loader = write_loader(os.path.join(directory, "ld-musl-fake.so.1"), output)
    executable = os.path.join(directory, "python-under-test")
    return write_bytes(executable, make_elf(loader, bits=bits, little=little))


def run_program(executable: str | None, platform: str = "linux-x86_64") -> str:
    """Run the program as ``__main__`` and return what it wrote to stdout."""
    saved_executable = sys.executable
    saved_argv = sys.argv
    saved_platform = os.environ.get(PLATFORM_VARIABLE)
    stdout = io.StringIO()
    sys.executable = typing.cast("str", executable)
    sys.argv = ["_musllinux.py"]
    os.environ[PLATFORM_VARIABLE] = platform
    try:
        with warnings.catch_warnings(), contextlib.redirect_stdout(stdout):
            # runpy warns when another test has imported the module already.
            warnings.simplefilter("ignore", RuntimeWarning)
            runpy.run_module(PROGRAM, run_name="__main__")
    finally:
        sys.executable = saved_executable
        sys.argv = saved_argv
        if saved_platform is None:
            del os.environ[PLATFORM_VARIABLE]
        else:
            os.environ[PLATFORM_VARIABLE] = saved_platform
    return stdout.getvalue()


def split_report(output: str) -> list[str]:
    """Split a report into its platform line, version numbers and tag text."""
    plat, musl, tags = output.split("\n", 2)
    assert musl.startswith("musl: ")
    numbers = ".".join(re.findall(r"\d+", musl))
    return [plat, f"musl: {numbers}", tags]


def no_musl(platform: str = "linux-x86_64") -> str:
    return f"plat: {platform}\nmusl: None\ntags: "


@pytest.fixture
def directory() -> Iterator[str]:
    with tempfile.TemporaryDirectory(prefix="nanolize-loader-") as name:
        yield name


def test_musl_1_2_2_gives_tags_from_its_minor_down_to_zero(directory: str) -> None:
    executable = write_musl_executable(directory, MUSL_X86_64)

    output = run_program(executable)

    plat, musl, tags = output.split("\n", 2)
    assert plat == "plat: linux-x86_64"
    assert musl.startswith("musl: ")
    assert [int(n) for n in re.findall(r"\d+", musl)] == [1, 2]
    assert tags == (
        "tags: musllinux_1_2_x86_64\n"
        "      musllinux_1_1_x86_64\n"
        "      musllinux_1_0_x86_64\n"
        "      "
    )


@pytest.mark.parametrize(
    ("loader_output", "version", "minors"),
    [
        ("musl libc (i386)\nVersion 1.2.1\n", "1.2", [2, 1, 0]),
        ("musl libc (aarch64)\nVersion 1.1.24\n", "1.1", [1, 0]),
        ("musl libc (x86_64)\nVersion 1.0.5\n", "1.0", [0]),
        ("musl libc (x86_64)\nVersion 2.3.0\n", "2.3", [3, 2, 1, 0]),
        (
            "musl libc (x86_64)\nVersion 12.10.3\n",
            "12.10",
            [10, 9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
        ),
        ("musl libc (x86_64)\nVersion 1.2", "1.2", [2, 1, 0]),
        ("musl libc (x86_64)\nVersion 1.1-git-22\nextra\n", "1.1", [1, 0]),
        ("musl\nVersion 0.9.15\n", "0.9", [9, 8, 7, 6, 5, 4, 3, 2, 1, 0]),
        ("\n\n   musl libc (x86_64)  \n\n\t Version 1.1.3 \n\n", "1.1", [1, 0]),
        ("musllike loader\nVersion 3.0 and more\nVersion 9.9\n", "3.0", [0]),
    ],
    ids=[
        "i386-1.2.1",
        "aarch64-1.1.24",
        "minor-zero",
        "major-two",
        "two-digit-numbers",
        "no-patch-number",
        "suffix-after-minor",
        "bare-musl-line",
        "blank-lines-and-indentation",
        "first-version-line-only",
    ],
)
def test_loader_output_decides_version_and_tags(
    directory: str, loader_output: str, version: str, minors: list[int]
) -> None:
    executable = write_musl_executable(directory, loader_output)
    major = version.split(".", maxsplit=1)[0]
    tags = [f"musllinux_{major}_{minor}_x86_64\n      " for minor in minors]

    output = run_program(executable)

    assert split_report(output) == [
        "plat: linux-x86_64",
        f"musl: {version}",
        "tags: " + "".join(tags),
    ]


@pytest.mark.parametrize(
    "loader_output",
    [
        "",
        "\n\n",
        "musl libc (invalid)\n",
        "musl libc (x86_64)\n\n   \n",
        "musl libc (unknown)\nVersion unknown\n",
        "musl libc (x86_64)\nVersion 1\n",
        "musl libc (x86_64)\nVersion 1.x\n",
        "musl libc (x86_64)\nversion 1.2.2\n",
        "musl libc (x86_64)\nVersion: 1.2.2\n",
        "musl libc (x86_64)\nmusl Version 1.2.2\n",
        "musl libc (x86_64)\nDynamic Program Loader\nVersion 1.2.2\n",
        "Musl libc (x86_64)\nVersion 1.2.2\n",
        "the musl libc (x86_64)\nVersion 1.2.2\n",
        "Version 1.2.2\nmusl libc (x86_64)\n",
        "ld.so (GNU libc)\nVersion 1.2.2\n",
    ],
    ids=[
        "empty",
        "blank-lines-only",
        "one-line",
        "one-line-then-blank-lines",
        "version-unknown",
        "major-only",
        "minor-not-a-number",
        "lowercase-version",
        "colon-after-version",
        "version-not-at-line-start",
        "version-on-third-line",
        "capitalised-musl",
        "musl-not-at-line-start",
        "lines-swapped",
        "not-musl",
    ],
)
def test_unrecognised_loader_output_gives_no_version_and_no_tags(
    directory: str, loader_output: str
) -> None:
    executable = write_musl_executable(directory, loader_output)

    assert run_program(executable) == no_musl()


@pytest.mark.parametrize("status", [0, 1, 127])
def test_exit_status_of_the_loader_does_not_matter(directory: str, status: int) -> None:
    loader = write_loader(
        os.path.join(directory, "ld-musl-fake.so.1"), MUSL_X86_64, status
    )
    executable = write_bytes(os.path.join(directory, "python"), make_elf(loader))

    assert split_report(run_program(executable)) == [
        "plat: linux-x86_64",
        "musl: 1.2",
        "tags: musllinux_1_2_x86_64\n      musllinux_1_1_x86_64\n"
        "      musllinux_1_0_x86_64\n      ",
    ]


@pytest.mark.parametrize(
    ("bits", "little"),
    [(64, True), (64, False), (32, True), (32, False)],
    ids=["64-bit-lsb", "64-bit-msb", "32-bit-lsb", "32-bit-msb"],
)
def test_loader_is_found_in_every_elf_layout(
    directory: str, bits: int, little: bool
) -> None:
    executable = write_musl_executable(
        directory, "musl libc (any)\nVersion 1.1.24\n", bits=bits, little=little
    )

    assert split_report(run_program(executable)) == [
        "plat: linux-x86_64",
        "musl: 1.1",
        "tags: musllinux_1_1_x86_64\n      musllinux_1_0_x86_64\n      ",
    ]


@pytest.mark.parametrize(
    ("platform", "arch"),
    [
        ("linux-x86_64", "x86_64"),
        ("linux-aarch64", "aarch64"),
        ("linux-i686", "i686"),
        ("linux-ppc64le", "ppc64le"),
        ("linux-arm.v7-hf", "arm_v7_hf"),
    ],
)
def test_architecture_of_the_tags_comes_from_the_platform(
    directory: str, platform: str, arch: str
) -> None:
    executable = write_musl_executable(directory, "musl libc\nVersion 1.1.0\n")

    assert split_report(run_program(executable, platform)) == [
        f"plat: {platform}",
        "musl: 1.1",
        f"tags: musllinux_1_1_{arch}\n      musllinux_1_0_{arch}\n      ",
    ]


def test_platform_that_is_not_linux_is_refused(directory: str) -> None:
    executable = write_musl_executable(directory, MUSL_X86_64)

    with pytest.raises(AssertionError, match="not linux"):
        run_program(executable, "macosx-11.0-arm64")


def test_executable_that_does_not_exist_has_no_musl(directory: str) -> None:
    missing = os.path.join(directory, "does-not-exist")

    assert run_program(missing) == no_musl()


def test_executable_that_is_a_directory_has_no_musl(directory: str) -> None:
    assert run_program(directory) == no_musl()


def test_executable_that_is_unknown_has_no_musl() -> None:
    assert run_program("") == no_musl()
    assert run_program(None) == no_musl()


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"\x7fELF",
        b"#!/bin/sh\nexit 0\n" + b" " * 64,
        b"\x7fELF" + bytes([3, 1, 1, 0]) + b"\0" * 120,
        b"\x7fELF" + bytes([2, 3, 1, 0]) + b"\0" * 120,
        make_elf("/lib/ld-musl-x86_64.so.1")[:40],
    ],
    ids=[
        "empty",
        "magic-only",
        "script",
        "unknown-class",
        "unknown-byte-order",
        "cut-in-header",
    ],
)
def test_executable_that_is_not_a_valid_elf_has_no_musl(
    directory: str, content: bytes
) -> None:
    executable = write_bytes(os.path.join(directory, "python"), content)

    assert run_program(executable) == no_musl()


def test_static_executable_without_interpreter_has_no_musl(directory: str) -> None:
    executable = write_bytes(os.path.join(directory, "python"), make_elf(None))

    assert run_program(executable) == no_musl()


def test_loader_whose_path_does_not_name_musl_is_not_asked(directory: str) -> None:
    # The loader answers like musl would, but its path does not say "musl":
    # it is named relative to the working directory, which may itself lie
    # below a directory with any name.
    marker = os.path.join(directory, "asked")
    loader = write_loader(os.path.join(directory, "ld-linux-x86-64.so.2"), "")
    script = (
        f"#!/bin/sh\n: > {shlex.quote(marker)}\n"
        f"printf '%s' {shlex.quote(MUSL_X86_64)} >&2\n"
    )
    write_bytes(loader, script.encode("utf-8"))
    executable = write_bytes(
        os.path.join(directory, "python"), make_elf("./ld-linux-x86-64.so.2")
    )
    saved = os.getcwd()
    os.chdir(directory)
    try:
        output = run_program(executable)
    finally:
        os.chdir(saved)

    assert output == no_musl()
    assert not os.path.exists(marker)


def test_same_loader_under_a_musl_name_is_asked(directory: str) -> None:
    write_loader(os.path.join(directory, "ld-musl-x86_64.so.1"), MUSL_X86_64)
    executable = write_bytes(
        os.path.join(directory, "python"), make_elf("./ld-musl-x86_64.so.1")
    )
    saved = os.getcwd()
    os.chdir(directory)
    try:
        output = run_program(executable)
    finally:
        os.chdir(saved)

    assert split_report(output) == [
        "plat: linux-x86_64",
        "musl: 1.2",
        "tags: musllinux_1_2_x86_64\n      musllinux_1_1_x86_64\n"
        "      musllinux_1_0_x86_64\n      ",
    ]


def test_musl_loader_that_cannot_be_started_is_an_error(directory: str) -> None:
    missing = os.path.join(directory, "ld-musl-missing.so.1")
    executable = write_bytes(os.path.join(directory, "python"), make_elf(missing))

    with pytest.raises(FileNotFoundError):
        run_program(executable)


def test_each_run_asks_the_loader_again(directory: str) -> None:
    loader = os.path.join(directory, "ld-musl-fake.so.1")
    executable = write_bytes(os.path.join(directory, "python"), make_elf(loader))

    write_loader(loader, "musl libc (x86_64)\nVersion 1.2.2\n")
    first = run_program(executable)
    write_loader(loader, "musl libc (x86_64)\nVersion 1.1.24\n")
    second = run_program(executable)
    write_loader(loader, "musl libc (x86_64)\n")
    third = run_program(executable)
    write_loader(loader, "musl libc (x86_64)\nVersion 1.2.2\n")
    fourth = run_program(executable)

    assert split_report(first) == [
        "plat: linux-x86_64",
        "musl: 1.2",
        "tags: musllinux_1_2_x86_64\n      musllinux_1_1_x86_64\n"
        "      musllinux_1_0_x86_64\n      ",
    ]
    assert split_report(second) == [
        "plat: linux-x86_64",
        "musl: 1.1",
        "tags: musllinux_1_1_x86_64\n      musllinux_1_0_x86_64\n      ",
    ]
    assert third == no_musl()
    assert fourth == first
