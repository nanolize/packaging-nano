"""The musllinux tags among ``packaging.tags.platform_tags()`` on Linux.

``sys.executable`` is pointed at a tiny ELF file in a temporary directory whose
``PT_INTERP`` entry names a stand-in loader: a shell script that prints to
standard error what a musl loader prints.  The platform is fixed through
``_PYTHON_HOST_PLATFORM``, which ``sysconfig.get_platform()`` reads.
"""

from __future__ import annotations

import os
import platform
import shlex
import struct
import sys
import tempfile
import typing

import pytest

from packaging import tags

if typing.TYPE_CHECKING:
    from collections.abc import Iterator

PLATFORM_VARIABLE = "_PYTHON_HOST_PLATFORM"
PT_LOAD = 1
PT_INTERP = 3

pytestmark = pytest.mark.skipif(
    platform.system() != "Linux", reason="musllinux tags are derived on Linux only"
)


def make_elf(interpreter: str | None) -> bytes:
    """Build a 64-bit ELF image with ``PT_LOAD`` and, if asked, ``PT_INTERP``."""
    ident = b"\x7fELF" + bytes([2, 1, 1, 0]) + b"\0" * 8
    header_format = "<HHIQQQIHHHHHH"
    entry_format = "<IIQQQQQQ"
    header_size = len(ident) + struct.calcsize(header_format)
    entry_size = struct.calcsize(entry_format)
    count = 1 if interpreter is None else 2
    data = b"" if interpreter is None else os.fsencode(interpreter) + b"\0"
    data_offset = header_size + entry_size * count
    fields = (3, 62, 1, 0, header_size, 0, 0, header_size, entry_size, count, 0, 0, 0)
    image = ident + struct.pack(header_format, *fields)
    image += struct.pack(entry_format, PT_LOAD, 4, 0, 0, 0, data_offset, data_offset, 1)
    if interpreter is not None:
        fields = (PT_INTERP, 4, data_offset, 0, 0, len(data), len(data), 1)
        image += struct.pack(entry_format, *fields)
    return image + data


def write_bytes(path: str, content: bytes) -> str:
    with open(path, "wb") as f:
        f.write(content)
    return path


def write_musl_executable(directory: str, output: str) -> str:
    """Write an executable whose loader, named like musl's, prints ``output``."""
    loader = os.path.join(directory, "ld-musl-fake.so.1")
    script = f"#!/bin/sh\nprintf '%s' {shlex.quote(output)} >&2\nexit 1\n"
    write_bytes(loader, script.encode("utf-8"))
    os.chmod(loader, 0o700)
    return write_bytes(os.path.join(directory, "python-under-test"), make_elf(loader))


def musllinux_tags(executable: str, host_platform: str) -> list[str]:
    """Return the musllinux tags of ``platform_tags()`` for an interpreter."""
    saved_executable = sys.executable
    saved_platform = os.environ.get(PLATFORM_VARIABLE)
    sys.executable = executable
    os.environ[PLATFORM_VARIABLE] = host_platform
    try:
        found = list(tags.platform_tags())
    finally:
        sys.executable = saved_executable
        if saved_platform is None:
            del os.environ[PLATFORM_VARIABLE]
        else:
            os.environ[PLATFORM_VARIABLE] = saved_platform
    return [tag for tag in found if "musl" in tag]


@pytest.fixture
def directory() -> Iterator[str]:
    with tempfile.TemporaryDirectory(prefix="nanolize-loader-") as name:
        yield name


def test_one_architecture_gets_a_tag_for_each_minor_downwards(directory: str) -> None:
    executable = write_musl_executable(
        directory, "musl libc (powerpc64le)\nVersion 1.2.5\nDynamic Program Loader\n"
    )

    assert musllinux_tags(executable, "linux-ppc64le") == [
        "musllinux_1_2_ppc64le",
        "musllinux_1_1_ppc64le",
        "musllinux_1_0_ppc64le",
    ]


def test_each_architecture_in_turn_gets_all_minors(directory: str) -> None:
    # An armv8l platform is compatible with armv8l and then armv7l.
    executable = write_musl_executable(directory, "musl libc (armhf)\nVersion 1.1.24\n")

    assert musllinux_tags(executable, "linux-armv8l") == [
        "musllinux_1_1_armv8l",
        "musllinux_1_0_armv8l",
        "musllinux_1_1_armv7l",
        "musllinux_1_0_armv7l",
    ]


def test_minor_zero_gets_one_tag(directory: str) -> None:
    executable = write_musl_executable(directory, "musl libc (s390x)\nVersion 2.0.0\n")

    assert musllinux_tags(executable, "linux-s390x") == ["musllinux_2_0_s390x"]


@pytest.mark.parametrize(
    "loader_output",
    ["", "musl libc (invalid)\n", "musl libc (unknown)\nVersion unknown\n"],
    ids=["empty", "one-line", "version-unknown"],
)
def test_loader_without_a_version_gives_no_musllinux_tag(
    directory: str, loader_output: str
) -> None:
    executable = write_musl_executable(directory, loader_output)

    assert musllinux_tags(executable, "linux-riscv64") == []


def test_interpreter_without_a_musl_loader_gives_no_musllinux_tag(
    directory: str,
) -> None:
    static = write_bytes(os.path.join(directory, "static"), make_elf(None))
    script = write_bytes(os.path.join(directory, "script"), b"#!/bin/sh\nexit 0\n")
    missing = os.path.join(directory, "does-not-exist")

    assert musllinux_tags(static, "linux-riscv64") == []
    assert musllinux_tags(script, "linux-riscv64") == []
    assert musllinux_tags(missing, "linux-riscv64") == []
