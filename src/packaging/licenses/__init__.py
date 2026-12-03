# This file is dual licensed under the terms of the Apache License, Version
# 2.0, and the BSD License. See the LICENSE file in the root of this repository
# for complete details.

from __future__ import annotations

__lazy_modules__ = {f"{__spec__.parent}._spdx"}

import re
from typing import NewType, cast

from ._spdx import EXCEPTIONS, LICENSES

__all__ = [
    "InvalidLicenseExpression",
    "NormalizedLicenseExpression",
    "canonicalize_license_expression",
]


def __dir__() -> list[str]:
    return __all__


license_ref_allowed = re.compile("^[A-Za-z0-9.-]+$")

NormalizedLicenseExpression = NewType("NormalizedLicenseExpression", str)

_BINARY = {"or", "and", "with"}
_OPERATORS = _BINARY | {"(", ")"}
_REF = "LicenseRef-"


class InvalidLicenseExpression(ValueError):
    pass


def _well_formed(tokens: list[str]) -> bool:
    """Operands and binary operators alternate and parentheses balance (WITH counts as binary)."""
    depth, want_operand = 0, True
    for token in tokens:
        if token == "(":
            depth += 1
            if not want_operand:
                return False
        elif token == ")":
            depth -= 1
            if want_operand or depth < 0:
                return False
        elif (token in _BINARY) == want_operand:
            return False
        else:
            want_operand = not want_operand
    return not (depth or want_operand)


def canonicalize_license_expression(
    raw_license_expression: str,
) -> NormalizedLicenseExpression:
    invalid = InvalidLicenseExpression(
        f"Invalid license expression: {raw_license_expression!r}"
    )
    if not raw_license_expression:
        raise invalid
    spaced = raw_license_expression.replace("(", " ( ").replace(")", " ) ")

    # lower-cased reference -> the user's spelling behind a canonical prefix
    refs: dict[str, str] = {}
    for ref in spaced.split():
        if ref.lower().startswith(_REF.lower()):
            if not ref.isascii():
                raise InvalidLicenseExpression(
                    f"Invalid licenseref (non-ASCII): {ref!r}"
                )
            refs.setdefault(ref.lower(), _REF + ref[len(_REF) :])

    tokens = spaced.lower().split()
    if not _well_formed(tokens):
        raise invalid

    out: list[str] = []
    after_license = False
    for following, token in zip([*tokens[1:], ")"], tokens):
        if token in _OPERATORS:
            if token == "with" and (not after_license or following in _OPERATORS):
                raise invalid
            out.append(token.upper())
            after_license = False
        elif out and out[-1] == "WITH":
            if token not in EXCEPTIONS:
                raise InvalidLicenseExpression(f"Unknown license exception: {token!r}")
            out.append(EXCEPTIONS[token]["id"])
        else:
            name = token.removesuffix("+")
            plus = token[len(name) :]
            if name.startswith(_REF.lower()):
                if plus or not license_ref_allowed.match(name[len(_REF) :]):
                    raise InvalidLicenseExpression(f"Invalid licenseref: {token!r}")
                out.append(refs[name])
            elif name in LICENSES:
                out.append(LICENSES[name]["id"] + plus)
            else:
                raise InvalidLicenseExpression(f"Unknown license: {name!r}")
            after_license = True
    return cast(
        "NormalizedLicenseExpression",
        " ".join(out).replace("( ", "(").replace(" )", ")"),
    )
