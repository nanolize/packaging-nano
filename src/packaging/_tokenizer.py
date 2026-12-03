from __future__ import annotations

import contextlib
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, NoReturn

from .specifiers import Specifier

if TYPE_CHECKING:
    from collections.abc import Generator, Mapping


@dataclass(slots=True)
class Token:
    name: str
    text: str
    position: int


class ParserSyntaxError(Exception):
    def __init__(self, message: str, *, source: str, span: tuple[int, int]) -> None:
        self.span = span
        self.message = message
        self.source = source
        super().__init__()

    def __str__(self) -> str:
        start, end = self.span
        underline = " " * start + "~" * (end - start) + "^"
        return f"{self.message}\n    {self.source}\n    {underline}"


DEFAULT_RULES: dict[str, re.Pattern[str]] = {
    name: re.compile(pattern, re.IGNORECASE if name == "SPECIFIER" else 0)
    for name, pattern in {
        "LEFT_PARENTHESIS": r"\(",
        "RIGHT_PARENTHESIS": r"\)",
        "LEFT_BRACKET": r"\[",
        "RIGHT_BRACKET": r"\]",
        "SEMICOLON": r";",
        "COMMA": r",",
        "QUOTED_STRING": r"""(('[^']*')|("[^"]*"))""",
        "OP": r"(===|==|~=|!=|<=|>=|<|>)",
        "BOOLOP": r"\b(or|and)\b",
        "IN": r"\bin\b",
        "NOT": r"\bnot\b",
        "VARIABLE": r"\b(python_version|python_full_version|os[._]name"
        r"|sys[._]platform|platform_(release|system)"
        r"|platform[._](version|machine|python_implementation)"
        r"|python_implementation|implementation_(name|version)|extras?"
        r"|dependency_groups)\b",
        "SPECIFIER": Specifier._specifier_regex_str,
        "AT": r"\@",
        "URL": r"\S+",
        "IDENTIFIER": r"\b[a-zA-Z0-9][a-zA-Z0-9._-]*\b",
        "SPECIFIER_LIST": r"[\t\x20-\x28\x2a-\x3a\x3c-\x7e]*(?=[;)]|\Z)",
        "VERSION_PREFIX_TRAIL": r"\.\*",
        "VERSION_LOCAL_LABEL_TRAIL": r"\+[a-z0-9]+(?:[-_\.][a-z0-9]+)*",
        "WS": r"[ \t]+",
        "END": r"\Z",
    }.items()
}


class Tokenizer:
    """A successful ``check`` loads ``next_token``, which ``read`` must take
    before anything else is tried."""

    __slots__ = ("next_token", "position", "rules", "source")

    def __init__(self, source: str, *, rules: Mapping[str, re.Pattern[str]]) -> None:
        self.source = source
        self.rules = rules
        self.next_token: Token | None = None
        self.position = 0

    def match_pattern(self, pattern: re.Pattern[str]) -> re.Match[str] | None:
        assert self.next_token is None, (
            f"Cannot match a pattern, already have {self.next_token!r}"
        )
        match = pattern.match(self.source, self.position)
        if match is not None:
            self.position = match.end()
        return match

    def consume(self, name: str) -> None:
        assert name in self.rules, f"Unknown token name: {name!r}"
        self.match_pattern(self.rules[name])

    def peek(self, name: str) -> Token | None:
        match = self.rules[name].match(self.source, self.position)
        return None if match is None else Token(name, match[0], self.position)

    def check(self, name: str, *, peek: bool = False) -> bool:
        assert self.next_token is None, (
            f"Cannot check for {name!r}, already have {self.next_token!r}"
        )
        assert name in self.rules, f"Unknown token name: {name!r}"
        match = self.rules[name].match(self.source, self.position)
        if match is not None and not peek:
            self.next_token = Token(name, match[0], self.position)
        return match is not None

    def consume_token(self, token: Token) -> None:
        assert token.position == self.position
        self.position += len(token.text)
        self.next_token = None

    def expect(self, name: str, *, expected: str) -> Token:
        if not self.check(name):
            self.raise_syntax_error(f"Expected {expected}")
        return self.read()

    def read(self) -> Token:
        token = self.next_token
        assert token is not None
        self.consume_token(token)
        return token

    def raise_syntax_error(
        self,
        message: str,
        *,
        span_start: int | None = None,
        span_end: int | None = None,
    ) -> NoReturn:
        raise ParserSyntaxError(
            message,
            source=self.source,
            span=(
                self.position if span_start is None else span_start,
                self.position if span_end is None else span_end,
            ),
        )

    @contextlib.contextmanager
    def enclosing_tokens(
        self, open_token: str, close_token: str, *, around: str
    ) -> Generator[None]:
        """``open_token`` must have been checked already."""
        open_position = self.position
        token = self.read()
        assert token.name == open_token, f"Expected {open_token!r}, have {token!r}"
        yield
        if not self.check(close_token):
            self.raise_syntax_error(
                f"Expected matching {close_token} for {open_token}, after {around}",
                span_start=open_position,
            )
        self.read()
