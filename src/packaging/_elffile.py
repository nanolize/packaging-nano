# ELF layout: https://refspecs.linuxfoundation.org/elf/gabi4+/ch4.eheader.html
from __future__ import annotations

__lazy_modules__ = {"struct", "typing"}

import enum
import os
import struct
from typing import IO


class ELFInvalid(ValueError):
    pass


class EIClass(enum.IntEnum):
    C32 = 1
    C64 = 2


class EIData(enum.IntEnum):
    Lsb = 1
    Msb = 2


class EMachine(enum.IntEnum):
    I386 = 3
    S390 = 22
    Arm = 40
    X8664 = 62
    AArch64 = 183


# class -> (file header after e_ident, program header, indexes of p_type, p_offset, p_filesz)
_LAYOUTS = {
    1: ("HHIIIIIHHH", "IIIIIIII", (0, 1, 4)),
    2: ("HHIQQQIHHH", "IIQQQQQQ", (0, 2, 5)),
}
_PT_INTERP = 3


class ELFFile:
    def __init__(self, f: IO[bytes]) -> None:
        self._f = f
        try:
            ident = self._read("16B")
        except struct.error as e:
            raise ELFInvalid("unable to parse identification") from e
        magic = bytes(ident[:4])
        if magic != b"\x7fELF":
            raise ELFInvalid(f"invalid magic: {magic!r}")
        self.capacity, self.encoding = ident[4:6]
        try:
            e_fmt, p_fmt, self._p_idx = _LAYOUTS[self.capacity]
            order = {1: "<", 2: ">"}[self.encoding]
        except KeyError as e:
            raise ELFInvalid(
                f"unrecognized capacity ({self.capacity}) or "
                f"encoding ({self.encoding})"
            ) from e
        self._p_fmt = order + p_fmt
        try:
            (
                _,
                self.machine,
                _,
                _,
                self._e_phoff,
                _,
                self.flags,
                _,
                self._e_phentsize,
                self._e_phnum,
            ) = self._read(order + e_fmt)
        except struct.error as e:
            raise ELFInvalid("unable to parse machine and section information") from e

    def _read(self, fmt: str) -> tuple[int, ...]:
        return struct.unpack(fmt, self._f.read(struct.calcsize(fmt)))

    @property
    def interpreter(self) -> str | None:
        """Path in the PT_INTERP program header, None if there is none."""
        p_type, p_offset, p_filesz = self._p_idx
        for index in range(self._e_phnum):
            self._f.seek(self._e_phoff + self._e_phentsize * index)
            try:
                header = self._read(self._p_fmt)
            except struct.error:
                continue
            if header[p_type] == _PT_INTERP:
                self._f.seek(header[p_offset])
                return os.fsdecode(self._f.read(header[p_filesz])).strip("\0")
        return None
