"""What the ``packaging._musllinux`` program prints for hand-made executables.

``sys.executable`` is pointed at a tiny ELF file whose ``PT_INTERP`` entry
names a stand-in loader: a shell script that prints to standard error what a
musl loader prints.  The platform is fixed through ``_PYTHON_HOST_PLATFORM``,
which ``sysconfig.get_platform()`` reads.
"""

from __future__ import annotations

import contextlib
import io
import os
import runpy
import shlex
import struct
import sys
import typing
import warnings

from packaging import tags

if typing.TYPE_CHECKING:
    from collections.abc import Iterator

PROGRAM = "packaging._musllinux"
PLATFORM_VARIABLE = "_PYTHON_HOST_PLATFORM"
PT_LOAD = 1
PT_INTERP = 3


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


def write_loader(path: str, output: str) -> str:
    """Write a script that prints ``output`` to standard error, like a loader."""
    script = f"#!/bin/sh\nprintf '%s' {shlex.quote(output)} >&2\nexit 1\n"
    write_bytes(path, script.encode("utf-8"))
    os.chmod(path, 0o700)
    return path


def write_musl_executable(
    directory: os.PathLike[str],
    output: str,
    *,
    bits: int = 64,
    little: bool = True,
    name: str = "python-under-test",
) -> str:
    """Write an executable whose loader, named like musl's, prints ``output``."""
    loader = write_loader(os.path.join(directory, f"ld-musl-{name}.so.1"), output)
    executable = os.path.join(directory, name)
    return write_bytes(executable, make_elf(loader, bits=bits, little=little))


@contextlib.contextmanager
def interpreter(
    executable: str | None, platform: str
) -> Iterator[None]:
    """Stand in for the running interpreter and its platform."""
    saved_executable = sys.executable
    saved_argv = sys.argv
    saved_platform = os.environ.get(PLATFORM_VARIABLE)
    sys.executable = typing.cast("str", executable)
    sys.argv = ["_musllinux.py"]
    os.environ[PLATFORM_VARIABLE] = platform
    try:
        yield
    finally:
        sys.executable = saved_executable
        sys.argv = saved_argv
        if saved_platform is None:
            del os.environ[PLATFORM_VARIABLE]
        else:
            os.environ[PLATFORM_VARIABLE] = saved_platform


def run_program(executable: str | None, platform: str = "linux-x86_64") -> str:
    """Run the program as ``__main__`` and return what it wrote to stdout."""
    stdout = io.StringIO()
    with interpreter(executable, platform), warnings.catch_warnings():
        # runpy warns when the module has been imported already.
        warnings.simplefilter("ignore", RuntimeWarning)
        with contextlib.redirect_stdout(stdout):
            runpy.run_module(PROGRAM, run_name="__main__")
    return stdout.getvalue()


def run_with_loader(directory: os.PathLike[str], output: str) -> str:
    return run_program(write_musl_executable(directory, output))


def musllinux_tags(executable: str, platform: str) -> list[str]:
    """Return the musllinux tags of ``packaging.tags.platform_tags()``."""
    with interpreter(executable, platform):
        found = list(tags.platform_tags())
    return [tag for tag in found if "musl" in tag]


def scenario_loader_musl_1_2_2_on_linux_x86_64(tmp_path: os.PathLike[str]) -> str:
    return run_with_loader(
        tmp_path, "musl libc (x86_64)\nVersion 1.2.2\nDynamic Program Loader\n"
    )


def scenario_loader_musl_1_1_24_on_linux_aarch64(tmp_path: os.PathLike[str]) -> str:
    loader_output = "musl libc (aarch64)\nVersion 1.1.24\n"
    return run_program(write_musl_executable(tmp_path, loader_output), "linux-aarch64")


def scenario_loader_musl_1_2_1_in_32_bit_executable(tmp_path: os.PathLike[str]) -> str:
    executable = write_musl_executable(
        tmp_path, "musl libc (i386)\nVersion 1.2.1\n", bits=32
    )
    return run_program(executable, "linux-i686")


def scenario_loader_in_big_endian_executable(tmp_path: os.PathLike[str]) -> str:
    executable = write_musl_executable(
        tmp_path, "musl libc (s390x)\nVersion 1.2.4\n", little=False
    )
    return run_program(executable, "linux-s390x")


def scenario_loader_version_with_minor_zero(tmp_path: os.PathLike[str]) -> str:
    return run_with_loader(tmp_path, "musl libc (x86_64)\nVersion 1.0.5\n")


def scenario_loader_version_0_0(tmp_path: os.PathLike[str]) -> str:
    return run_with_loader(tmp_path, "musl libc (x86_64)\nVersion 0.0\n")


def scenario_loader_version_with_two_digit_numbers(tmp_path: os.PathLike[str]) -> str:
    return run_with_loader(tmp_path, "musl libc (x86_64)\nVersion 12.10.3\n")


def scenario_loader_version_with_leading_zeros(tmp_path: os.PathLike[str]) -> str:
    return run_with_loader(tmp_path, "musl libc (x86_64)\nVersion 01.02.3\n")


def scenario_loader_version_without_patch_number(tmp_path: os.PathLike[str]) -> str:
    return run_with_loader(tmp_path, "musl libc (x86_64)\nVersion 1.2")


def scenario_loader_version_followed_by_git_suffix(tmp_path: os.PathLike[str]) -> str:
    return run_with_loader(tmp_path, "musl libc (x86_64)\nVersion 1.1-git-22\n")


def scenario_loader_output_with_blank_lines_and_indentation(
    tmp_path: os.PathLike[str],
) -> str:
    return run_with_loader(
        tmp_path, "\n\n   musl libc (x86_64)  \n\n\t Version 1.1.3 \n\n"
    )


def scenario_loader_output_with_crlf_line_endings(tmp_path: os.PathLike[str]) -> str:
    return run_with_loader(tmp_path, "musl libc (x86_64)\r\nVersion 1.2.2\r\n")


def scenario_loader_output_empty(tmp_path: os.PathLike[str]) -> str:
    return run_with_loader(tmp_path, "")


def scenario_loader_output_of_one_line(tmp_path: os.PathLike[str]) -> str:
    return run_with_loader(tmp_path, "musl libc (invalid)\n")


def scenario_loader_version_unknown(tmp_path: os.PathLike[str]) -> str:
    return run_with_loader(tmp_path, "musl libc (unknown)\nVersion unknown\n")


def scenario_loader_version_with_major_only(tmp_path: os.PathLike[str]) -> str:
    return run_with_loader(tmp_path, "musl libc (x86_64)\nVersion 1\n")


def scenario_loader_version_keyword_in_lowercase(tmp_path: os.PathLike[str]) -> str:
    return run_with_loader(tmp_path, "musl libc (x86_64)\nversion 1.2.2\n")


def scenario_loader_version_on_third_line(tmp_path: os.PathLike[str]) -> str:
    return run_with_loader(
        tmp_path, "musl libc (x86_64)\nDynamic Program Loader\nVersion 1.2.2\n"
    )


def scenario_loader_first_line_capitalised_musl(tmp_path: os.PathLike[str]) -> str:
    return run_with_loader(tmp_path, "Musl libc (x86_64)\nVersion 1.2.2\n")


def scenario_loader_first_line_not_musl(tmp_path: os.PathLike[str]) -> str:
    return run_with_loader(tmp_path, "ld.so (GNU libc)\nVersion 1.2.2\n")


def scenario_loader_first_line_only_starts_with_musl(tmp_path: os.PathLike[str]) -> str:
    return run_with_loader(tmp_path, "musllike loader\nVersion 3.1 and more\n")


def scenario_platform_with_dot_and_dash_in_architecture(
    tmp_path: os.PathLike[str],
) -> str:
    executable = write_musl_executable(tmp_path, "musl libc\nVersion 1.1.0\n")
    return run_program(executable, "linux-arm.v7-hf")


def scenario_executable_missing(tmp_path: os.PathLike[str]) -> str:
    return run_program(os.path.join(tmp_path, "does-not-exist"))


def scenario_executable_is_a_directory(tmp_path: os.PathLike[str]) -> str:
    return run_program(os.fspath(tmp_path))


def scenario_executable_empty_string() -> str:
    return run_program("")


def scenario_executable_none() -> str:
    return run_program(None)


def scenario_executable_empty_file(tmp_path: os.PathLike[str]) -> str:
    return run_program(write_bytes(os.path.join(tmp_path, "python"), b""))


def scenario_executable_shell_script(tmp_path: os.PathLike[str]) -> str:
    script = b"#!/bin/sh\nexit 0\n" + b" " * 64
    return run_program(write_bytes(os.path.join(tmp_path, "python"), script))


def scenario_executable_elf_cut_in_header(tmp_path: os.PathLike[str]) -> str:
    image = make_elf("/lib/ld-musl-x86_64.so.1")[:40]
    return run_program(write_bytes(os.path.join(tmp_path, "python"), image))


def scenario_executable_static_without_interpreter(tmp_path: os.PathLike[str]) -> str:
    return run_program(write_bytes(os.path.join(tmp_path, "python"), make_elf(None)))


def scenario_interpreter_path_without_musl_in_it(tmp_path: os.PathLike[str]) -> str:
    # Named relative to the working directory: the path of ``tmp_path`` itself
    # must not decide whether the loader counts as musl.
    loader = os.path.join(tmp_path, "ld-linux-x86-64.so.2")
    write_loader(loader, "musl libc (x86_64)\nVersion 1.2.2\n")
    image = make_elf("./ld-linux-x86-64.so.2")
    executable = write_bytes(os.path.join(tmp_path, "python"), image)
    saved = os.getcwd()
    os.chdir(tmp_path)
    try:
        return run_program(executable)
    finally:
        os.chdir(saved)


def scenario_loader_changed_between_two_runs(tmp_path: os.PathLike[str]) -> list[str]:
    executable = write_musl_executable(tmp_path, "musl libc (x86_64)\nVersion 1.2.2\n")
    first = run_program(executable)
    write_musl_executable(tmp_path, "musl libc (x86_64)\nVersion 1.1.24\n")
    second = run_program(executable)
    write_musl_executable(tmp_path, "musl libc (x86_64)\n")
    third = run_program(executable)
    return [first, second, third]


def scenario_tags_platform_tags_on_linux_armv8l(
    tmp_path: os.PathLike[str],
) -> list[str]:
    loader_output = "musl libc (armhf)\nVersion 1.2.3\n"
    executable = write_musl_executable(tmp_path, loader_output, name="python-armv8l")
    return musllinux_tags(executable, "linux-armv8l")


def scenario_tags_platform_tags_on_linux_ppc64le(
    tmp_path: os.PathLike[str],
) -> list[str]:
    loader_output = "musl libc (ppc)\nVersion 1.1.24\n"
    executable = write_musl_executable(tmp_path, loader_output, name="python-ppc64le")
    return musllinux_tags(executable, "linux-ppc64le")


def scenario_tags_platform_tags_twice_after_loader_changed(
    tmp_path: os.PathLike[str],
) -> list[list[str]]:
    newer = "musl libc (s390x)\nVersion 1.2.2\n"
    older = "musl libc (s390x)\nVersion 1.1.24\n"
    executable = write_musl_executable(tmp_path, newer, name="python-s390x")
    first = musllinux_tags(executable, "linux-s390x")
    write_musl_executable(tmp_path, older, name="python-s390x")
    second = musllinux_tags(executable, "linux-s390x")
    return [first, second]
