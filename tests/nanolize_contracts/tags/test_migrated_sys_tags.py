"""Original tests of sys_tags() and interpreter_name(), written against the
public interface of packaging.tags.

The originals put stand-ins in the place of private helpers of the module.
Here the same inputs are given where the interpreter itself keeps them:
sys.implementation.name, platform.system, platform.mac_ver and the platform
and configuration variables of sysconfig.
"""

from __future__ import annotations

import collections.abc
import contextlib
import logging
import platform
import sys
import sysconfig
from typing import TYPE_CHECKING

import pytest

from packaging import tags

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator


@contextlib.contextmanager
def interpreter_named(name: str) -> Iterator[None]:
    original = sys.implementation.name
    sys.implementation.name = name.lower()
    try:
        yield
    finally:
        sys.implementation.name = original


@contextlib.contextmanager
def system_named(name: str) -> Iterator[None]:
    original = platform.system
    platform.system = lambda: name
    try:
        yield
    finally:
        platform.system = original


@contextlib.contextmanager
def sysconfig_platform(name: str) -> Iterator[None]:
    original = sysconfig.get_platform
    sysconfig.get_platform = lambda: name
    try:
        yield
    finally:
        sysconfig.get_platform = original


@contextlib.contextmanager
def config_vars(lookup: Callable[[str], object]) -> Iterator[None]:
    original = sysconfig.get_config_var
    sysconfig.get_config_var = lookup
    try:
        yield
    finally:
        sysconfig.get_config_var = original


@contextlib.contextmanager
def mac_version(release: str, machine: str) -> Iterator[None]:
    def mac_ver(
        release_: str = "",
        versioninfo: tuple[str, str, str] = ("", "", ""),
        machine_: str = "",
    ) -> tuple[str, tuple[str, str, str], str]:
        del release_, versioninfo, machine_
        return (release, ("", "", ""), machine)

    original = platform.mac_ver
    platform.mac_ver = mac_ver
    try:
        yield
    finally:
        platform.mac_ver = original


class Recorder(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.DEBUG)
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(record.getMessage())


@contextlib.contextmanager
def debug_messages() -> Iterator[list[str]]:
    """Collect what is logged at DEBUG or above while the block runs."""
    root = logging.getLogger()
    handler = Recorder()
    level = root.level
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    try:
        yield handler.messages
    finally:
        root.setLevel(level)
        root.removeHandler(handler)


def version_nodot(version: tuple[int, ...]) -> str:
    return "".join(map(str, version))


def cpython_abis() -> list[str]:
    """The ABIs cpython_tags() works out itself for the running interpreter."""
    return [
        tag.abi
        for tag in tags.cpython_tags(platforms=["plat"])
        if tag.abi not in {"abi3", "abi3t", "none"}
    ]


class TestSysTags:
    @pytest.mark.parametrize(
        ("name", "expected"),
        [("CPython", "cp"), ("PyPy", "pp"), ("Jython", "jy"), ("IronPython", "ip")],
    )
    def test_interpreter_name(self, name: str, expected: str) -> None:
        with interpreter_named(name):
            result = tags.interpreter_name()
        assert result == expected

    def test_iterator(self) -> None:
        assert isinstance(tags.sys_tags(), collections.abc.Iterator)

    def test_mac_cpython(self) -> None:
        with contextlib.ExitStack() as stack:
            stack.enter_context(interpreter_named("CPython"))
            if sys.platform != "darwin":
                stack.enter_context(system_named("Darwin"))
                stack.enter_context(mac_version("10.5", "x86_64"))
            abis = cpython_abis()
            platforms = list(tags.mac_platforms())
            result = list(tags.sys_tags())
        assert len(abis) == 1
        assert result[0] == tags.Tag(
            "cp" + version_nodot(sys.version_info[:2]), abis[0], platforms[0]
        )
        assert result[-1] == tags.Tag(
            "py" + version_nodot((sys.version_info[0], 0)), "none", "any"
        )

    def test_windows_cpython(self) -> None:
        with contextlib.ExitStack() as stack:
            stack.enter_context(interpreter_named("CPython"))
            if sys.platform != "win32":
                stack.enter_context(system_named("Windows"))
                stack.enter_context(sysconfig_platform("win-amd64"))
            abis = cpython_abis()
            platforms = list(tags.platform_tags())
            result = list(tags.sys_tags())
        interpreter = "cp" + version_nodot(sys.version_info[:2])
        assert len(abis) == 1
        expected = tags.Tag(interpreter, abis[0], platforms[0])
        assert result[0] == expected
        expected = tags.Tag(
            "py" + version_nodot((sys.version_info[0], 0)), "none", "any"
        )
        assert result[-1] == expected

    def test_linux_cpython(self) -> None:
        with contextlib.ExitStack() as stack:
            stack.enter_context(interpreter_named("CPython"))
            if not sys.platform.startswith("linux"):
                stack.enter_context(system_named("Linux"))
                stack.enter_context(sysconfig_platform("linux_x86_64"))
            abis = cpython_abis()
            platforms = list(tags.platform_tags())
            result = list(tags.sys_tags())
        expected_interpreter = "cp" + version_nodot(sys.version_info[:2])
        assert len(abis) == 1
        assert result[0] == tags.Tag(expected_interpreter, abis[0], platforms[0])
        expected = tags.Tag(
            "py" + version_nodot((sys.version_info[0], 0)), "none", "any"
        )
        assert result[-1] == expected

    def test_generic(self) -> None:
        with system_named("Generic"), interpreter_named("generic"):
            result = list(tags.sys_tags())
        expected = tags.Tag(
            "py" + version_nodot((sys.version_info[0], 0)), "none", "any"
        )
        assert result[-1] == expected

    def test_warn_forwarded_to_generic_tags(self) -> None:
        # On non-CPython interpreters ``generic_tags()`` is the primary tag
        # source, so ``sys_tags(warn=...)`` must forward the flag to it: the
        # interpreter version it then looks up reports an unset configuration
        # variable in the log only when it is asked to warn.
        real = sysconfig.get_config_var

        def lookup(name: str) -> object:
            return None if name == "py_version_nodot" else real(name)

        with interpreter_named("generic"), config_vars(lookup):
            with debug_messages() as warned:
                list(tags.sys_tags(warn=True))
            with debug_messages() as silent:
                list(tags.sys_tags())
        assert [m for m in warned if "py_version_nodot" in m] == [
            "Config variable 'py_version_nodot' is unset, "
            "Python ABI tag may be incorrect"
        ]
        assert [m for m in silent if "py_version_nodot" in m] == []

    def test_pypy_first_none_any_tag(self) -> None:
        # When building the complete list of pypy tags, make sure the first
        # <interpreter>-none-any one is pp3-none-any
        with interpreter_named("PyPy"):
            result = list(tags.sys_tags())

        first = next(t for t in result if t.abi == "none" and t.platform == "any")
        assert first == tags.Tag("pp3", "none", "any")

    def test_cpython_first_none_any_tag(self) -> None:
        # When building the complete list of cpython tags, make sure the first
        # <interpreter>-none-any one is cpxx-none-any
        with interpreter_named("CPython"):
            result = list(tags.sys_tags())
            interpreter = f"cp{tags.interpreter_version()}"

        # Find the first tag that is ABI- and platform-agnostic.
        first = next(t for t in result if t.abi == "none" and t.platform == "any")
        assert first == tags.Tag(interpreter, "none", "any")

    def test_emscripten(self) -> None:
        expected_interpreter = "cp" + version_nodot(sys.version_info[:2])
        config = {
            "Py_GIL_DISABLED": 0,
        }
        with contextlib.ExitStack() as stack:
            stack.enter_context(interpreter_named("CPython"))
            stack.enter_context(config_vars(config.get))
            stack.enter_context(system_named("Emscripten"))
            stack.enter_context(sysconfig_platform("emscripten-5.0.3-wasm32"))
            platforms = list(tags.platform_tags())
            result = list(tags.sys_tags())
        assert platforms == ["emscripten_5_0_3_wasm32"]
        assert result[0] == tags.Tag(
            expected_interpreter, expected_interpreter, "emscripten_5_0_3_wasm32"
        )

    def test_pyemscripten(self) -> None:
        expected_interpreter = "cp" + version_nodot(sys.version_info[:2])
        config = {
            "PYEMSCRIPTEN_PLATFORM_VERSION": "2026_0",
        }
        with contextlib.ExitStack() as stack:
            stack.enter_context(config_vars(config.get))
            stack.enter_context(interpreter_named("CPython"))
            stack.enter_context(system_named("Emscripten"))
            stack.enter_context(sysconfig_platform("emscripten-5.0.3-wasm32"))
            platforms = list(tags.platform_tags())
            result = list(tags.sys_tags())
        assert platforms == [
            "pyemscripten_2026_0_wasm32",
            "emscripten_5_0_3_wasm32",
        ]
        assert result[0] == tags.Tag(
            expected_interpreter, expected_interpreter, "pyemscripten_2026_0_wasm32"
        )
