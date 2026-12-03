from __future__ import annotations

__lazy_modules__ = {"re", "warnings", f"{__spec__.parent}._elffile"}

import collections
import contextlib
import functools
import os
import re
import sys
import warnings
from typing import TYPE_CHECKING, NamedTuple

from ._elffile import EIClass, EIData, ELFFile, EMachine

if TYPE_CHECKING:
    import types
    from collections.abc import Generator, Iterator, Sequence

EF_ARM_ABIMASK = 0xFF000000
EF_ARM_ABI_VER5 = 0x05000000
EF_ARM_ABI_FLOAT_HARD = 0x00000400

_ALLOWED_ARCHS = {
    "x86_64",
    "aarch64",
    "ppc64",
    "ppc64le",
    "s390x",
    "loongarch64",
    "riscv64",
}


@contextlib.contextmanager
def _parse_elf(path: str) -> Generator[ELFFile | None]:
    try:
        with open(path, "rb") as f:
            yield ELFFile(f)
    except (OSError, TypeError, ValueError):
        yield None


def _is_32bit_lsb(f: ELFFile | None, machine: EMachine) -> bool:
    return (
        f is not None
        and f.capacity == EIClass.C32
        and f.encoding == EIData.Lsb
        and f.machine == machine
    )


def _is_linux_armhf(executable: str) -> bool:
    # hard-float ABI: https://static.docs.arm.com/ihi0044/g/aaelf32.pdf
    hard_v5 = EF_ARM_ABI_VER5 | EF_ARM_ABI_FLOAT_HARD
    with _parse_elf(executable) as f:
        return (
            _is_32bit_lsb(f, EMachine.Arm)
            and f.flags & (EF_ARM_ABIMASK | EF_ARM_ABI_FLOAT_HARD) == hard_v5
        )


def _is_linux_i686(executable: str) -> bool:
    with _parse_elf(executable) as f:
        return _is_32bit_lsb(f, EMachine.I386)


def _have_compatible_abi(executable: str, archs: Sequence[str]) -> bool:
    if "armv7l" in archs:
        return _is_linux_armhf(executable)
    if "i686" in archs:
        return _is_linux_i686(executable)
    return any(arch in _ALLOWED_ARCHS for arch in archs)


# Last minor of each glibc major; a guess of 50 for majors whose series is still open.
_LAST_GLIBC_MINOR: dict[int, int] = collections.defaultdict(lambda: 50)


class _GLibCVersion(NamedTuple):
    major: int
    minor: int


def _glibc_version_string_confstr() -> str | None:
    try:
        # e.g. "glibc 2.17"
        version_string: str | None = os.confstr("CS_GNU_LIBC_VERSION")
        assert version_string is not None
        _, version = version_string.rsplit()
    except (AssertionError, AttributeError, OSError, ValueError):
        return None
    return version


def _glibc_version_string_ctypes() -> str | None:
    try:
        import ctypes  # noqa: PLC0415
    except ImportError:
        return None
    # CDLL(None) is the running process, i.e. the libc the interpreter is linked to;
    # it raises OSError on musl with a statically linked interpreter.
    try:
        process_namespace = ctypes.CDLL(None)
    except OSError:
        return None
    try:
        gnu_get_libc_version = process_namespace.gnu_get_libc_version
    except AttributeError:
        # not glibc
        return None
    gnu_get_libc_version.restype = ctypes.c_char_p
    version_str: str | bytes = gnu_get_libc_version()
    if isinstance(version_str, bytes):
        version_str = version_str.decode("ascii")
    return version_str


def _glibc_version_string() -> str | None:
    return _glibc_version_string_confstr() or _glibc_version_string_ctypes()


def _parse_glibc_version(version_str: str) -> _GLibCVersion:
    # Vendors append to the version ("2.20-2014.11"), so only the start is matched.
    m = re.match(r"([0-9]+)\.([0-9]+)", version_str)
    if not m:
        warnings.warn(
            f"Expected glibc version with 2 components major.minor, got: {version_str}",
            RuntimeWarning,
            stacklevel=2,
        )
        return _GLibCVersion(-1, -1)
    return _GLibCVersion(*map(int, m.groups()))


@functools.lru_cache
def _get_glibc_version() -> _GLibCVersion:
    version_str = _glibc_version_string()
    if version_str is None:
        return _GLibCVersion(-1, -1)
    return _parse_glibc_version(version_str)


@functools.lru_cache(maxsize=1)
def _get_manylinux_module() -> types.ModuleType | None:
    try:
        return __import__("_manylinux")
    except ImportError:
        return None


_LEGACY_MANYLINUX_MAP: dict[_GLibCVersion, str] = {
    _GLibCVersion(2, 17): "manylinux2014",
    _GLibCVersion(2, 12): "manylinux2010",
    _GLibCVersion(2, 5): "manylinux1",
}


# PEP 600: a distributor's _manylinux module may veto tags.
def _is_compatible(arch: str, version: _GLibCVersion) -> bool:
    if _get_glibc_version() < version:
        return False
    module = _get_manylinux_module()
    if module is None:
        return True
    if hasattr(module, "manylinux_compatible"):
        result = module.manylinux_compatible(version[0], version[1], arch)
        return result is None or bool(result)
    legacy = _LEGACY_MANYLINUX_MAP.get(version)
    return legacy is None or bool(getattr(module, f"{legacy}_compatible", True))


def platform_tags(archs: Sequence[str]) -> Iterator[str]:
    if not _have_compatible_abi(sys.executable, archs):
        return
    # Oldest glibc 2 minor worth trying, exclusive: 2.5 came with CentOS 5 (x86),
    # 2.17 with the first releases of the other architectures.
    oldest_minor = 4 if set(archs) & {"x86_64", "i686"} else 16
    current = _GLibCVersion(*_get_glibc_version())
    newest = [current] + [
        _GLibCVersion(major, _LAST_GLIBC_MINOR[major])
        for major in range(current.major - 1, 1, -1)
    ]
    for arch in archs:
        for major, max_minor in newest:
            for minor in range(max_minor, oldest_minor if major == 2 else -1, -1):
                glibc = _GLibCVersion(major, minor)
                if _is_compatible(arch, glibc):
                    yield f"manylinux_{major}_{minor}_{arch}"
                    if legacy := _LEGACY_MANYLINUX_MAP.get(glibc):
                        yield f"{legacy}_{arch}"
