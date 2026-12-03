# ruff: noqa: INP001
"""Restoring state on a marker whose text was already asked for.

Stands for ``test_restoring_state_discards_cached_serialization`` of
``tests/test_markers.py``.  The original builds the two legacy states from the
parsed tree of the replacement marker; here they are what a pickle of
``Marker('sys_platform == "win32"')`` written by packaging 26.0 (a plain
``__dict__``) and by packaging 26.1 (``(None, {slot: value})``) hands to
``Marker.__setstate__``.
"""

from __future__ import annotations

import io
import pickle

import pytest

from packaging.markers import Marker

# Pickle protocol 2, layout of packaging 26.1: the state is (None, {slot: value}).
SLOTS_PICKLE_SYS_PLATFORM_EQ_WIN32 = (
    b"\x80\x02cpackaging.markers\nMarker\nq\x00)\x81q\x01N}q\x02X\x08\x00"
    b"\x00\x00_markersq\x03]q\x04cpackaging._parser\nVariable\nq\x05)\x81"
    b"q\x06N}q\x07X\x05\x00\x00\x00valueq\x08X\x0c\x00\x00\x00sys_platfor"
    b"mq\ts\x86q\nbcpackaging._parser\nOp\nq\x0b)\x81q\x0cN}q\rh\x08X\x02"
    b"\x00\x00\x00==q\x0es\x86q\x0fbcpackaging._parser\nValue\nq\x10)\x81q"
    b"\x11N}q\x12h\x08X\x05\x00\x00\x00win32q\x13s\x86q\x14b\x87q\x15as\x86"
    b"q\x16b."
)

# Pickle protocol 2, layout of packaging 26.0: the state is a plain __dict__.
DICT_PICKLE_SYS_PLATFORM_EQ_WIN32 = (
    b"\x80\x02cpackaging.markers\nMarker\nq\x00)\x81q\x01}q\x02X\x08\x00\x00"
    b"\x00_markersq\x03]q\x04cpackaging._parser\nVariable\nq\x05)\x81q\x06N}"
    b"q\x07X\x05\x00\x00\x00valueq\x08X\x0c\x00\x00\x00sys_platformq\ts\x86"
    b"q\nbcpackaging._parser\nOp\nq\x0b)\x81q\x0cN}q\rh\x08X\x02\x00\x00"
    b"\x00==q\x0es\x86q\x0fbcpackaging._parser\nValue\nq\x10)\x81q\x11N}q\x12"
    b"h\x08X\x05\x00\x00\x00win32q\x13s\x86q\x14b\x87q\x15asb."
)


class CapturedState:
    """Keeps the state a pickle would hand to ``Marker.__setstate__``."""

    state: object = None

    def __setstate__(self, state: object) -> None:
        self.state = state


class StateCapturingUnpickler(pickle.Unpickler):
    """Reads a pickled marker, keeping its state instead of building it."""

    def find_class(self, module_name: str, global_name: str) -> object:
        if (module_name, global_name) == ("packaging.markers", "Marker"):
            return CapturedState
        return super().find_class(module_name, global_name)


def pickled_state(data: bytes) -> object:
    captured = StateCapturingUnpickler(io.BytesIO(data)).load()
    assert isinstance(captured, CapturedState)
    return captured.state


@pytest.mark.parametrize("format", ["string", "dict", "slots"])
def test_restoring_state_discards_cached_serialization(format: str) -> None:
    marker = Marker('os_name == "posix"')
    assert str(marker) == 'os_name == "posix"'
    replacement = Marker('sys_platform == "win32"')
    state: object = str(replacement)
    if format == "dict":
        state = pickled_state(DICT_PICKLE_SYS_PLATFORM_EQ_WIN32)
        assert isinstance(state, dict)
    elif format == "slots":
        state = pickled_state(SLOTS_PICKLE_SYS_PLATFORM_EQ_WIN32)
        assert isinstance(state, tuple)

    marker.__setstate__(state)

    assert str(marker) == str(replacement)
    assert hash(marker) == hash(replacement)
    assert marker == replacement
