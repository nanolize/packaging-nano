"""Original tests of interpreter version, CPython and generic ABI defaults,
written against the public interface of packaging.tags.

The originals put stand-ins in the place of private helpers of the module.
Here the same inputs are given where the interpreter itself keeps them: the
configuration variables of sysconfig, sys.version_info and platform.mac_ver.
"""

from __future__ import annotations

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
def config_vars(lookup: Callable[[str], object]) -> Iterator[None]:
    original = sysconfig.get_config_var
    sysconfig.get_config_var = lookup
    try:
        yield
    finally:
        sysconfig.get_config_var = original


@contextlib.contextmanager
def version_info(value: tuple[int, ...]) -> Iterator[None]:
    original = sys.version_info
    sys.version_info = value  # type: ignore[assignment]
    try:
        yield
    finally:
        sys.version_info = original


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


class TestInterpreterVersion:
    def test_warn(self) -> None:
        # warn=True reaches the lookup of the configuration variable: an unset
        # variable is then reported in the log, and is not without it.
        with config_vars(lambda _name: None):
            with debug_messages() as warned:
                tags.interpreter_version(warn=True)
            with debug_messages() as silent:
                tags.interpreter_version()
        assert [m for m in warned if "py_version_nodot" in m] == [
            "Config variable 'py_version_nodot' is unset, "
            "Python ABI tag may be incorrect"
        ]
        assert [m for m in silent if "py_version_nodot" in m] == []

    def test_python_version_nodot(self) -> None:
        with config_vars(lambda _name: "NN"):
            version = tags.interpreter_version()
        assert version == "NN"

    @pytest.mark.parametrize(
        ("info", "version_str"),
        [
            ((1, 2, 3), "12"),
            ((1, 12, 3), "112"),
            ((11, 2, 3), "112"),
            ((11, 12, 3), "1112"),
            ((1, 2, 13), "12"),
        ],
    )
    def test_sys_version_info(
        self, info: tuple[int, int, int], version_str: str
    ) -> None:
        with config_vars(lambda _name: None), version_info(info):
            version = tags.interpreter_version()
        assert version == version_str


class TestMacOSPlatforms:
    @pytest.mark.parametrize("arch", ["x86_64", "i386"])
    def test_arch_detection(self, arch: str) -> None:
        if sys.platform != "darwin" or platform.mac_ver()[2] != arch:
            with mac_version("10.14", arch):
                first = next(tags.mac_platforms((10, 14)))
        else:
            first = next(tags.mac_platforms((10, 14)))
        assert first.endswith(arch)


class TestCPythonTags:
    def test_python_version_defaults(self) -> None:
        tag = next(tags.cpython_tags(abis=["abi3"], platforms=["any"]))
        interpreter = "cp" + "".join(map(str, sys.version_info[:2]))
        assert interpreter == tag.interpreter

    def test_abi_defaults(self) -> None:
        # A build without debug support has the one ABI "cp38".
        with config_vars({"Py_DEBUG": 0}.get):
            result = list(tags.cpython_tags((3, 8), platforms=["any"]))
        assert tags.Tag("cp38", "cp38", "any") in result
        assert tags.Tag("cp38", "abi3", "any") in result
        assert tags.Tag("cp38", "none", "any") in result

    def test_abi_defaults_needs_underscore(self) -> None:
        with config_vars({"Py_DEBUG": 0}.get):
            result = list(tags.cpython_tags((3, 11), platforms=["any"]))
        assert tags.Tag("cp311", "cp311", "any") in result
        assert tags.Tag("cp311", "abi3", "any") in result
        assert tags.Tag("cp311", "none", "any") in result


def generic_abis() -> list[str]:
    """The ABIs generic_tags() works out itself, before the "none" it adds."""
    result = list(tags.generic_tags(interpreter="sillywalk", platforms=["any"]))
    abis = [tag.abi for tag in result]
    assert abis[-1] == "none"
    return abis[:-1]


class TestGenericTags:
    def test__generic_abi_macos(self) -> None:
        with config_vars(lambda _name: ".cpython-37m-darwin.so"):
            abis = generic_abis()
        assert abis == ["cp37m"]

    def test__generic_abi_linux_cpython(self) -> None:
        config = {
            "Py_DEBUG": False,
            "WITH_PYMALLOC": True,
            "EXT_SUFFIX": ".cpython-37m-x86_64-linux-gnu.so",
        }
        with config_vars(config.__getitem__):
            cpython = list(tags.cpython_tags((3, 7), platforms=["any"]))
            abis = generic_abis()
        # They are identical
        assert [tag.abi for tag in cpython if tag.interpreter == "cp37"] == [
            "cp37m",
            "abi3",
            "none",
        ]
        assert abis == ["cp37m"]

    def test__generic_abi_linux_pypy(self) -> None:
        # issue gh-606
        config = {
            "Py_DEBUG": False,
            "EXT_SUFFIX": ".pypy39-pp73-x86_64-linux-gnu.so",
        }
        with config_vars(config.__getitem__):
            abis = generic_abis()
        assert abis == ["pypy39_pp73"]

    def test_abis_default(self) -> None:
        with config_vars({"EXT_SUFFIX": ".abi.so"}.get):
            result = list(tags.generic_tags(interpreter="sillywalk", platforms=["any"]))
        assert result == [
            tags.Tag("sillywalk", "abi", "any"),
            tags.Tag("sillywalk", "none", "any"),
        ]
