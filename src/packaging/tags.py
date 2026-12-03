# This file is dual licensed under the terms of the Apache License, Version
# 2.0, and the BSD License. See the LICENSE file in the root of this repository
# for complete details.

from __future__ import annotations

__lazy_modules__ = {
    "importlib.machinery",
    "operator",
    "platform",
    "re",
    "struct",
    "subprocess",
    "sysconfig",
    f"{__spec__.parent}",
}

import logging
import operator
import platform
import re
import struct
import subprocess
import sys
import sysconfig
from collections.abc import Iterable, Iterator, Sequence
from importlib.machinery import EXTENSION_SUFFIXES
from typing import TYPE_CHECKING, TypeVar, cast

from . import _manylinux, _musllinux

if TYPE_CHECKING:
    from collections.abc import Callable
    from collections.abc import Set as AbstractSet

__all__ = [
    "INTERPRETER_SHORT_NAMES",
    "AppleVersion",
    "InvalidTag",
    "PythonVersion",
    "Tag",
    "TooManyTagsError",
    "UnsortedTagsError",
    "android_platforms",
    "compatible_tags",
    "cpython_tags",
    "create_compatible_tags_selector",
    "generic_tags",
    "interpreter_abi",
    "interpreter_name",
    "interpreter_version",
    "ios_platforms",
    "mac_platforms",
    "parse_tag",
    "platform_tags",
    "pure_python_tags",
    "sys_tags",
]


def __dir__() -> list[str]:
    return __all__


logger = logging.getLogger(__name__)

PythonVersion = Sequence[int]
AppleVersion = tuple[int, int]

_T = TypeVar("_T")

INTERPRETER_SHORT_NAMES: dict[str, str] = {
    "python": "py",
    "cpython": "cp",
    "pypy": "pp",
    "ironpython": "ip",
    "jython": "jy",
}


def _compute_32_bit_interpreter() -> bool:
    return struct.calcsize("P") == 4


_32_BIT_INTERPRETER = _compute_32_bit_interpreter()

_SLOTS = ("_interpreter", "_abi", "_platform")


class UnsortedTagsError(ValueError):
    pass


class InvalidTag(ValueError):
    pass


class TooManyTagsError(ValueError):
    pass


class Tag:
    __slots__ = ["_abi", "_hash", "_interpreter", "_platform"]

    def __init__(self, interpreter: str, abi: str, platform: str) -> None:
        self._interpreter = interpreter.lower()
        self._abi = abi.lower()
        self._platform = platform.lower()
        # tags are hashed far more often than they are made
        self._hash = hash((self._interpreter, self._abi, self._platform))

    @property
    def interpreter(self) -> str:
        return self._interpreter

    @property
    def abi(self) -> str:
        return self._abi

    @property
    def platform(self) -> str:
        return self._platform

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Tag):
            return NotImplemented
        # the hash differs for most unequal tags, which settles it cheaply
        return (
            self._hash == other._hash
            and self._platform == other._platform
            and self._abi == other._abi
            and self._interpreter == other._interpreter
        )

    def __hash__(self) -> int:
        return self._hash

    def __str__(self) -> str:
        return f"{self._interpreter}-{self._abi}-{self._platform}"

    def __repr__(self) -> str:
        return f"<{self} @ {id(self)}>"

    def __getstate__(self) -> tuple[str, str, str]:
        return (self._interpreter, self._abi, self._platform)

    def __setstate__(self, state: object) -> None:
        values: object = None
        if isinstance(state, tuple):
            if len(state) == 3:
                values = state
            elif len(state) == 2 and isinstance(state[1], dict):
                # (None, {slot: value}): pickles made before __getstate__ existed
                values = tuple(
                    v.lower() if isinstance(v, str) else None
                    for v in map(state[1].get, _SLOTS)
                )
        if not (values and all(isinstance(v, str) for v in values)):
            raise TypeError(f"Cannot restore Tag from {state!r}")
        self._interpreter, self._abi, self._platform = values
        self._hash = hash(values)


def parse_tag(
    tag: str, *, validate_order: bool = False, limit: int | None = None
) -> frozenset[Tag]:
    """Expand a compressed tag set; more than ``limit`` tags raise TooManyTagsError."""
    if limit is not None and limit < 0:
        raise ValueError("limit must be non-negative")

    components = [component.split(".") for component in tag.split("-")]
    tag_count = 1
    for parts in components:
        if "" in parts:
            raise InvalidTag(
                f"Tag {tag!r} has an empty component: {'.'.join(parts)!r}"
            )
        if validate_order and parts != sorted(parts):
            raise UnsortedTagsError(
                f"Tag component {'.'.join(parts)!r} is not in sorted order per PEP 425"
            )
    for parts in components:
        tag_count *= len(parts)
    if limit is not None and tag_count > limit:
        raise TooManyTagsError(
            f"Compressed tag set would generate {tag_count} tags, "
            f"exceeding limit {limit}"
        )
    try:
        interpreters, abis, platforms = components
    except ValueError as exc:
        raise InvalidTag(f"Tag {tag!r} must have exactly three components") from exc
    for interpreter in interpreters:
        if not interpreter.isidentifier():
            raise InvalidTag(f"Tag {tag!r} has an invalid interpreter: {interpreter!r}")
    return frozenset(
        Tag(interpreter, abi, platform_)
        for interpreter in interpreters
        for abi in abis
        for platform_ in platforms
    )


def _get_config_var(name: str, warn: bool = False) -> int | str | None:
    value: int | str | None = sysconfig.get_config_var(name)
    if value is None and warn:
        logger.debug(
            "Config variable '%s' is unset, Python ABI tag may be incorrect", name
        )
    return value


def _normalize_string(string: str) -> str:
    return string.replace(".", "_").replace("-", "_").replace(" ", "_")


def _is_threaded_cpython(abis: list[str]) -> bool:
    """Whether the first ABI is a free-threaded one, like "cp313t"."""
    m = abis and re.match(r"cp\d+(.*)", abis[0])
    return bool(m) and "t" in m.group(1)


def _stable_abi_applies(python_version: PythonVersion) -> bool:
    return len(python_version) > 1 and tuple(python_version) >= (3, 2)


def _abi3_applies(python_version: PythonVersion, threading: bool) -> bool:
    return _stable_abi_applies(python_version) and not threading


def _abi3t_applies(python_version: PythonVersion, threading: bool) -> bool:
    return _stable_abi_applies(python_version) and threading


def _cpython_abis(py_version: PythonVersion, warn: bool = False) -> Iterator[str]:
    py_version = tuple(py_version)
    version = _version_nodot(py_version[:2])
    threading = debug = pymalloc = ucs4 = ""
    with_debug = _get_config_var("Py_DEBUG", warn)
    # Windows has no Py_DEBUG config variable; debug builds show in other ways.
    if with_debug or (
        with_debug is None
        and (hasattr(sys, "gettotalrefcount") or "_d.pyd" in EXTENSION_SUFFIXES)
    ):
        debug = "d"
    if py_version >= (3, 13) and _get_config_var("Py_GIL_DISABLED", warn):
        threading = "t"
    if py_version < (3, 8):
        with_pymalloc = _get_config_var("WITH_PYMALLOC", warn)
        if with_pymalloc or with_pymalloc is None:
            pymalloc = "m"
        if py_version < (3, 3):
            unicode_size = _get_config_var("Py_UNICODE_SIZE", warn)
            if unicode_size == 4 or (
                unicode_size is None and sys.maxunicode == 0x10FFFF
            ):
                ucs4 = "u"
    yield f"cp{version}{threading}{debug}{pymalloc}{ucs4}"
    if py_version >= (3, 8) and debug:
        # debug builds of 3.8+ also load extensions built without debug
        yield f"cp{version}{threading}"


def cpython_tags(
    python_version: PythonVersion | None = None,
    abis: Iterable[str] | None = None,
    platforms: Iterable[str] | None = None,
    *,
    warn: bool = False,
) -> Iterator[Tag]:
    if not python_version:
        python_version = sys.version_info[:2]

    interpreter = f"cp{_version_nodot(python_version[:2])}"

    if abis is None:
        abis = _cpython_abis(python_version, warn) if len(python_version) > 1 else []
    abis = list(abis)
    threading = _is_threaded_cpython(abis)
    # these are yielded after the specific ABIs, whatever the caller passed
    for explicit_abi in ("abi3", "abi3t", "none") if threading else ("abi3", "none"):
        if explicit_abi in abis:
            abis.remove(explicit_abi)

    platforms = list(platform_tags() if platforms is None else platforms)
    stable_abis = [
        abi
        for abi, applies in (("abi3", _abi3_applies), ("abi3t", _abi3t_applies))
        if applies(python_version, threading)
    ]
    for abi in (*abis, *stable_abis, "none"):
        for platform_ in platforms:
            yield Tag(interpreter, abi, platform_)

    if stable_abis:
        # the stable ABI of every older minor, down to 3.2 where it began
        for minor_version in range(python_version[1] - 1, 1, -1):
            interpreter = f"cp{_version_nodot((python_version[0], minor_version))}"
            for platform_ in platforms:
                for abi in stable_abis:
                    yield Tag(interpreter, abi, platform_)


def _generic_abi() -> Iterator[str]:
    """ABI read from EXT_SUFFIX, e.g. ".cpython-310-x86_64-linux-gnu.so" or ".pyd"."""
    ext_suffix = _get_config_var("EXT_SUFFIX", warn=True)
    if not isinstance(ext_suffix, str) or not ext_suffix.startswith("."):
        raise SystemError("invalid sysconfig.get_config_var('EXT_SUFFIX')")
    parts = ext_suffix.split(".")
    if len(parts) < 3:
        # no ABI in the suffix: CPython before 3.8 on Windows
        yield from _cpython_abis(sys.version_info[:2])
        return
    soabi = parts[1]
    fields = soabi.split("-")
    if soabi.startswith("cpython"):
        # non-Windows
        if len(fields) < 2 or not fields[1]:
            raise SystemError("invalid sysconfig.get_config_var('EXT_SUFFIX')")
        abi = "cp" + fields[1]
    elif soabi.startswith("cp"):
        # Windows
        abi = fields[0]
    elif soabi.startswith("pypy"):
        abi = "-".join(fields[:2])
    elif soabi.startswith("graalpy"):
        abi = "-".join(fields[:3])
    elif soabi:
        abi = soabi
    else:
        return
    yield _normalize_string(abi)


def generic_tags(
    interpreter: str | None = None,
    abis: Iterable[str] | None = None,
    platforms: Iterable[str] | None = None,
    *,
    warn: bool = False,
) -> Iterator[Tag]:
    if not interpreter:
        interpreter = interpreter_name() + interpreter_version(warn=warn)
    abis = list(_generic_abi() if abis is None else abis)
    platforms = list(platform_tags() if platforms is None else platforms)
    if "none" not in abis:
        abis.append("none")
    for abi in abis:
        for platform_ in platforms:
            yield Tag(interpreter, abi, platform_)


def _py_interpreter_range(py_version: PythonVersion) -> Iterator[str]:
    """py<major><minor>, py<major>, then the older minors newest first."""
    major, *minor = py_version[:2]
    if minor:
        yield f"py{major}{minor[0]}"
    yield f"py{major}"
    if minor:
        for older in range(minor[0] - 1, -1, -1):
            yield f"py{major}{older}"


def pure_python_tags(python_version: PythonVersion | None = None) -> Iterator[Tag]:
    if python_version is None:
        python_version = sys.version_info[:2]
    elif not python_version:
        raise ValueError("python_version must contain at least one item")
    for version in _py_interpreter_range(python_version):
        yield Tag(version, "none", "any")


def compatible_tags(
    python_version: PythonVersion | None = None,
    interpreter: str | None = None,
    platforms: Iterable[str] | None = None,
) -> Iterator[Tag]:
    if not python_version:
        python_version = sys.version_info[:2]
    platforms = list(platform_tags() if platforms is None else platforms)
    for version in _py_interpreter_range(python_version):
        for platform_ in platforms:
            yield Tag(version, "none", platform_)
    if interpreter:
        yield Tag(interpreter, "none", "any")
    yield from pure_python_tags(python_version)


def _mac_arch(arch: str, is_32bit: bool = _32_BIT_INTERPRETER) -> str:
    if not is_32bit:
        return arch
    if arch.startswith("ppc"):
        return "ppc"
    return "i386"


def _mac_binary_formats(version: AppleVersion, cpu_arch: str) -> list[str]:
    formats = [cpu_arch]
    if cpu_arch == "x86_64":
        if version < (10, 4):
            return []
        formats.extend(["intel", "fat64", "fat3"])

    elif cpu_arch == "i386":
        if version < (10, 4):
            return []
        formats.extend(["intel", "fat3", "fat"])

    elif cpu_arch == "ppc64":
        # 64-bit ppc support ended with 10.5
        if version > (10, 5) or version < (10, 4):
            return []
        formats.append("fat64")

    elif cpu_arch == "ppc":
        if version > (10, 6):
            return []
        formats.extend(["fat3", "fat"])

    if cpu_arch in {"arm64", "x86_64"}:
        formats.append("universal2")

    if cpu_arch in {"x86_64", "i386", "ppc64", "ppc", "intel"}:
        formats.append("universal")

    return formats


def _mac_version(version_str: str) -> AppleVersion:
    return cast("AppleVersion", tuple(map(int, version_str.split(".")[:2])))


def mac_platforms(
    version: AppleVersion | None = None, arch: str | None = None
) -> Iterator[str]:
    if version is None or arch is None:
        version_str, _, cpu_arch = platform.mac_ver()
        if version is None:
            version = _mac_version(version_str)
            if version == (10, 16):
                # macOS 11+ reports 10.16 to binaries built against an older SDK
                # unless SYSTEM_VERSION_COMPAT is off; ask a fresh interpreter.
                version_str = subprocess.run(
                    [
                        sys.executable,
                        "-sS",
                        "-c",
                        "import platform; print(platform.mac_ver()[0])",
                    ],
                    check=True,
                    env={"SYSTEM_VERSION_COMPAT": "0"},
                    stdout=subprocess.PIPE,
                    text=True,
                ).stdout
                version = _mac_version(version_str)
        if arch is None:
            arch = _mac_arch(cpu_arch)

    def tags(major: int, minor: int) -> Iterator[str]:
        for binary_format in _mac_binary_formats((major, minor), arch):
            yield f"macosx_{major}_{minor}_{binary_format}"

    if (10, 0) <= version < (11, 0):
        # 10.x: the minor is what changes between releases
        for minor_version in range(version[1], -1, -1):
            yield from tags(10, minor_version)

    if version >= (11, 0):
        # 11+: the major changes, and tags always use minor 0
        for major_version in range(version[0], 10, -1):
            yield from tags(major_version, 0)

        # 11+ also runs 10.x binaries: natively on x86_64, and on arm64 through
        # Rosetta, for which only the universal2 half of such a wheel is useful.
        for minor_version in range(16, 3, -1):
            if arch == "x86_64":
                yield from tags(10, minor_version)
            else:
                yield f"macosx_10_{minor_version}_universal2"


def ios_platforms(
    version: AppleVersion | None = None, multiarch: str | None = None
) -> Iterator[str]:
    if version is None:
        # platform.ios_ver() only exists on iOS
        _, release, _, _ = platform.ios_ver()  # type: ignore[attr-defined, unused-ignore]
        version = _mac_version(release)

    if multiarch is None:
        multiarch = sys.implementation._multiarch
    multiarch = multiarch.replace("-", "_")

    # iOS 12 is the first release Python supports.
    if version[0] < 12:
        return

    yield f"ios_{version[0]}_{version[1]}_{multiarch}"
    for minor in range(version[1] - 1, -1, -1):
        yield f"ios_{version[0]}_{minor}_{multiarch}"
    # No older major went past minor 9, so 0..9 covers them all.
    for major in range(version[0] - 1, 11, -1):
        for minor in range(9, -1, -1):
            yield f"ios_{major}_{minor}_{multiarch}"


def android_platforms(
    api_level: int | None = None, abi: str | None = None
) -> Iterator[str]:
    if platform.system() != "Android" and (api_level is None or abi is None):
        raise TypeError(
            "on non-Android platforms, the api_level and abi arguments are required"
        )

    if api_level is None:
        # the build-time minimum (sysconfig) can be lower than the running device's level
        api_level = platform.android_ver().api_level  # type: ignore[attr-defined]

    if abi is None:
        abi = sysconfig.get_platform().split("-")[-1]
    abi = _normalize_string(abi)

    # 16 is the first API level with 4 of the 5 ABIs and position-independent executables
    min_api_level = 16
    for ver in range(api_level, min_api_level - 1, -1):
        yield f"android_{ver}_{abi}"


def _linux_platforms(is_32bit: bool = _32_BIT_INTERPRETER) -> Iterator[str]:
    linux = _normalize_string(sysconfig.get_platform())
    if not linux.startswith("linux_"):
        # e.g. "linux" on 32-bit userspace of some builds
        yield linux
        return
    if is_32bit:
        # a 32-bit interpreter on a 64-bit kernel
        linux = {"linux_x86_64": "linux_i686", "linux_aarch64": "linux_armv8l"}.get(
            linux, linux
        )
    arch = linux.split("_", 1)[1]
    archs = {"armv8l": ["armv8l", "armv7l"]}.get(arch, [arch])
    for arch in archs:
        yield f"linux_{arch}"
    yield from _manylinux.platform_tags(archs)
    yield from _musllinux.platform_tags(archs)


def _emscripten_platforms() -> Iterator[str]:
    pyemscripten_platform_version = sysconfig.get_config_var(
        "PYEMSCRIPTEN_PLATFORM_VERSION"
    )
    if pyemscripten_platform_version:
        yield f"pyemscripten_{pyemscripten_platform_version}_wasm32"
    yield from _generic_platforms()


def _generic_platforms() -> Iterator[str]:
    yield _normalize_string(sysconfig.get_platform())


def platform_tags() -> Iterator[str]:
    match platform.system():
        case "Darwin":
            return mac_platforms()
        case "iOS":
            return ios_platforms()
        case "Android":
            return android_platforms()
        case "Linux":
            return _linux_platforms()
        case "Emscripten":
            return _emscripten_platforms()
        case _:
            return _generic_platforms()


def interpreter_name() -> str:
    name = sys.implementation.name
    return INTERPRETER_SHORT_NAMES.get(name) or name


def interpreter_version(*, warn: bool = False) -> str:
    version = _get_config_var("py_version_nodot", warn=warn)
    return str(version) if version else _version_nodot(sys.version_info[:2])


def _version_nodot(version: PythonVersion) -> str:
    return "".join(map(str, version))


def interpreter_abi() -> str:
    if interpreter_name() == "cp":
        return next(iter(_cpython_abis(sys.version_info[:2])))
    return next(iter(_generic_abi()))


def sys_tags(*, warn: bool = False) -> Iterator[Tag]:
    interp_name = interpreter_name()
    if interp_name == "cp":
        yield from cpython_tags(warn=warn)
        interp = "cp" + interpreter_version(warn=warn)
    else:
        yield from generic_tags(warn=warn)
        interp = "pp3" if interp_name == "pp" else None
    yield from compatible_tags(interpreter=interp)


def create_compatible_tags_selector(
    tags: Iterable[Tag],
) -> Callable[[Iterable[tuple[_T, AbstractSet[Tag]]]], Iterator[_T]]:
    """The selector yields the things with a supported tag, best tag first."""
    # reversed, so the first position of a repeated tag wins
    ranks = {tag: rank for rank, tag in reversed(list(enumerate(tags)))}

    def selector(
        tagged_things: Iterable[tuple[_T, AbstractSet[Tag]]],
    ) -> Iterator[_T]:
        ranked = [
            (min(ranks[tag] for tag in supported), thing)
            for thing, thing_tags in tagged_things
            if (supported := thing_tags & ranks.keys())
        ]
        ranked.sort(key=operator.itemgetter(0))
        return (thing for _, thing in ranked)

    return selector
