from __future__ import annotations

__lazy_modules__ = {
    "ast",
    f"{__spec__.parent}._tokenizer",
    f"{__spec__.parent}.specifiers",
}

import ast
from typing import Literal, NamedTuple, TypeAlias

from ._tokenizer import DEFAULT_RULES, ParserSyntaxError, Tokenizer
from .specifiers import InvalidSpecifier, SpecifierSet


class Node:
    __slots__ = ("value",)

    def __init__(self, value: str) -> None:
        self.value = value

    def __str__(self) -> str:
        return self.value

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}({self.value!r})>"

    def serialize(self) -> str:
        raise NotImplementedError

    def __getstate__(self) -> str:
        return self.value

    def __setstate__(self, state: object) -> None:
        name = self.__class__.__name__
        # Pickles written before 26.2 hold the slots as a dict, bare or in a pair.
        slots = state[1] if isinstance(state, tuple) and len(state) == 2 else state
        if isinstance(slots, dict) and "value" in slots:
            state = slots["value"]
            if not isinstance(state, str):
                raise TypeError(f"Cannot restore {name} value from {state!r}")
        elif not isinstance(state, str):
            raise TypeError(f"Cannot restore {name} from {state!r}")
        self.value = state


class Variable(Node):
    __slots__ = ()

    def serialize(self) -> str:
        return self.value


class Op(Node):
    __slots__ = ()
    serialize = Variable.serialize


class Value(Node):
    __slots__ = ()

    def serialize(self) -> str:
        for quote in "\"'":
            if quote not in self.value:
                return f"{quote}{self.value}{quote}"
        raise ValueError(
            "Cannot serialize marker value containing both quote characters"
        )


MarkerLogical = Literal["and", "or"]
MarkerItem = tuple[Variable | Value, Op, Variable | Value]
MarkerAtom: TypeAlias = "MarkerItem | MarkerList"
MarkerList: TypeAlias = "list[MarkerAtom | MarkerLogical]"


class ParsedRequirement(NamedTuple):
    name: str
    url: str
    extras: list[str]
    specifier: str | SpecifierSet
    marker: MarkerList | None


def parse_requirement(source: str) -> ParsedRequirement:
    tokenizer = Tokenizer(source, rules=DEFAULT_RULES)
    tokenizer.consume("WS")
    name = tokenizer.expect(
        "IDENTIFIER", expected="package name at the start of dependency specifier"
    ).text
    tokenizer.consume("WS")
    extras = _parse_extras(tokenizer)
    tokenizer.consume("WS")

    url = ""
    specifier: str | SpecifierSet = ""
    marker = None
    if tokenizer.check("AT"):
        tokenizer.read()
        tokenizer.consume("WS")
        start = tokenizer.position
        url = tokenizer.expect("URL", expected="URL after @").text
        expected = "semicolon (after URL and whitespace)"
        if not tokenizer.check("END", peek=True):
            tokenizer.expect("WS", expected="whitespace after URL")
    else:
        start = tokenizer.position
        specifier = _parse_specifier(tokenizer)
        tokenizer.consume("WS")
        expected = (
            "comma (within version specifier), semicolon (after version specifier)"
            if specifier
            else "semicolon (after name with no version specifier)"
        )
    if not tokenizer.check("END", peek=True):
        if not tokenizer.check("SEMICOLON"):
            tokenizer.raise_syntax_error(
                f"Expected {expected} or end", span_start=start
            )
        tokenizer.read()
        marker = _parse_marker(tokenizer)
        tokenizer.consume("WS")
    tokenizer.expect("END", expected="end of dependency specifier")
    return ParsedRequirement(name, url, extras, specifier, marker)


def _parse_extras(tokenizer: Tokenizer) -> list[str]:
    extras: list[str] = []
    if not tokenizer.check("LEFT_BRACKET"):
        return extras
    with tokenizer.enclosing_tokens("LEFT_BRACKET", "RIGHT_BRACKET", around="extras"):
        tokenizer.consume("WS")
        if tokenizer.check("IDENTIFIER"):
            extras.append(tokenizer.read().text)
            while True:
                tokenizer.consume("WS")
                if tokenizer.check("IDENTIFIER", peek=True):
                    tokenizer.raise_syntax_error("Expected comma between extra names")
                if not tokenizer.check("COMMA"):
                    break
                tokenizer.read()
                tokenizer.consume("WS")
                extras.append(
                    tokenizer.expect(
                        "IDENTIFIER", expected="extra name after comma"
                    ).text
                )
        tokenizer.consume("WS")
    return extras


def _parse_specifier(tokenizer: Tokenizer) -> str | SpecifierSet:
    if not tokenizer.check("LEFT_PARENTHESIS"):
        return _parse_version_many(tokenizer)
    with tokenizer.enclosing_tokens(
        "LEFT_PARENTHESIS", "RIGHT_PARENTHESIS", around="version specifier"
    ):
        return _parse_version_many(tokenizer)


def _parse_version_many(tokenizer: Tokenizer) -> str | SpecifierSet:
    """The set when the whole list parses in one pass, else the text the token
    loop read, which is where the errors are raised."""
    tokenizer.consume("WS")
    if tokenizer.position == len(tokenizer.source):
        return ""

    token = tokenizer.peek("SPECIFIER_LIST")
    if token is not None and token.text and "===" not in token.text:
        try:
            specifiers = SpecifierSet(token.text)
        except InvalidSpecifier:
            pass
        else:
            missing = token.text.count(",") + 1 - len(specifiers)
            if not missing or (
                specifiers
                and missing == 1
                and token.text.rstrip(" \t").endswith(",")
            ):
                tokenizer.consume_token(token)
                tokenizer.consume("WS")
                return specifiers

    parsed = ""
    while tokenizer.check("SPECIFIER"):
        start = tokenizer.position
        specifier = tokenizer.read().text
        parsed += specifier
        if tokenizer.check("VERSION_PREFIX_TRAIL", peek=True):
            tokenizer.raise_syntax_error(
                ".* suffix cannot be used with pre-release, post-release, "
                "dev or local versions"
                if specifier.startswith(("!=", "=="))
                else ".* suffix can only be used with `==` or `!=` operators",
                span_start=start,
                span_end=tokenizer.position + 1,
            )
        if tokenizer.check("VERSION_LOCAL_LABEL_TRAIL", peek=True):
            tokenizer.raise_syntax_error(
                "Local version label can only be used with `==` or `!=` operators",
                span_start=start,
                span_end=tokenizer.position,
            )
        tokenizer.consume("WS")
        if not tokenizer.check("COMMA"):
            break
        parsed += tokenizer.read().text
        tokenizer.consume("WS")
    tokenizer.consume("WS")
    return parsed


def parse_marker(source: str) -> MarkerList:
    tokenizer = Tokenizer(source, rules=DEFAULT_RULES)
    markers = _parse_marker(tokenizer)
    tokenizer.expect("END", expected="end of marker expression")
    return markers


def _parse_marker(tokenizer: Tokenizer) -> MarkerList:
    expression: MarkerList = [_parse_marker_atom(tokenizer)]
    while tokenizer.check("BOOLOP"):
        expression.append(tokenizer.read().text)  # type: ignore[arg-type]
        expression.append(_parse_marker_atom(tokenizer))
    return expression


def _parse_marker_atom(tokenizer: Tokenizer) -> MarkerAtom:
    tokenizer.consume("WS")
    if tokenizer.check("LEFT_PARENTHESIS"):
        with tokenizer.enclosing_tokens(
            "LEFT_PARENTHESIS", "RIGHT_PARENTHESIS", around="marker expression"
        ):
            tokenizer.consume("WS")
            atom: MarkerAtom = _parse_marker(tokenizer)
            tokenizer.consume("WS")
    else:
        left = _parse_marker_var(tokenizer)
        tokenizer.consume("WS")
        op = _parse_marker_op(tokenizer)
        tokenizer.consume("WS")
        atom = (left, op, _parse_marker_var(tokenizer))
    tokenizer.consume("WS")
    return atom


def _parse_marker_var(tokenizer: Tokenizer) -> Variable | Value:
    position = tokenizer.position
    match = tokenizer.match_pattern(tokenizer.rules["VARIABLE"])
    if match is not None:
        return process_env_var(match[0].replace(".", "_"))
    match = tokenizer.match_pattern(tokenizer.rules["QUOTED_STRING"])
    if match is None:
        tokenizer.raise_syntax_error("Expected a marker variable or quoted string")
    try:
        return process_python_str(match[0])
    except (SyntaxError, ValueError) as exc:
        raise ParserSyntaxError(
            "Invalid quoted string",
            source=tokenizer.source,
            span=(position, position + len(match[0])),
        ) from exc


def process_env_var(env_var: str) -> Variable:
    if env_var == "python_implementation":
        env_var = "platform_python_implementation"
    return Variable(env_var)


def process_python_str(python_str: str) -> Value:
    if "\\" not in python_str and python_str.isprintable():
        return Value(python_str[1:-1])
    return Value(str(ast.literal_eval(python_str)))


def _parse_marker_op(tokenizer: Tokenizer) -> Op:
    rules = tokenizer.rules
    if tokenizer.match_pattern(rules["IN"]) is not None:
        return Op("in")
    if tokenizer.match_pattern(rules["NOT"]) is not None:
        tokenizer.expect("WS", expected="whitespace after 'not'")
        tokenizer.expect("IN", expected="'in' after 'not'")
        return Op("not in")
    match = tokenizer.match_pattern(rules["OP"])
    if match is None:
        tokenizer.raise_syntax_error(
            "Expected marker operator, one of <=, <, !=, ==, >=, >, ~=, ===, in, not in"
        )
    return Op(match[0])
