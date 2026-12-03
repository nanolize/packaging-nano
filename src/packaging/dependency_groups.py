# This file is dual licensed under the terms of the Apache License, Version
# 2.0, and the BSD License. See the LICENSE file in the root of this repository
# for complete details.

from __future__ import annotations

__lazy_modules__ = {
    "collections.abc",
    f"{__spec__.parent}.errors",
    f"{__spec__.parent}.requirements",
}

import re
from collections.abc import Mapping, Sequence

from .errors import ExceptionGroup
from .requirements import InvalidRequirement, Requirement

__all__ = [
    "CyclicDependencyGroup",
    "DependencyGroupInclude",
    "DependencyGroupResolver",
    "DuplicateGroupNames",
    "InvalidDependencyGroupObject",
    "resolve_dependency_groups",
]


def __dir__() -> list[str]:
    return __all__


class DuplicateGroupNames(ValueError):
    pass


class CyclicDependencyGroup(ValueError):
    def __init__(self, requested_group: str, group: str, include_group: str) -> None:
        self.requested_group = requested_group
        self.group = group
        self.include_group = include_group
        reason = (
            f"{group} includes itself"
            if include_group == group
            else f"{include_group} -> {group}, {group} -> {include_group}"
        )
        super().__init__(
            f"Cyclic dependency group include while resolving {requested_group}: "
            f"{reason}"
        )

    def __reduce__(self) -> tuple[type[CyclicDependencyGroup], tuple[str, str, str]]:
        return (self.__class__, (self.requested_group, self.group, self.include_group))


class InvalidDependencyGroupObject(ValueError):
    pass


class DependencyGroupInclude:
    __slots__ = ("include_group",)

    def __init__(self, include_group: str) -> None:
        self.include_group = include_group

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}({self.include_group!r})"


def _normalize_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _raise_collected(errors: list[Exception], group: str) -> None:
    if errors:
        raise ExceptionGroup(
            f"[dependency-groups] data for {group!r} was malformed", errors
        )


class DependencyGroupResolver:
    def __init__(
        self,
        dependency_groups: Mapping[str, Sequence[str | Mapping[str, str]]],
    ) -> None:
        names: dict[str, list[str]] = {}
        self.dependency_groups: dict[str, Sequence[str | Mapping[str, str]]] = {}
        for name, value in dependency_groups.items():
            normalized = _normalize_name(name)
            names.setdefault(normalized, []).append(name)
            self.dependency_groups[normalized] = value
        self._parsed_groups: dict[
            str, tuple[Requirement | DependencyGroupInclude, ...]
        ] = {}
        self._resolve_cache: dict[str, tuple[Requirement, ...]] = {}

        errors: list[Exception] = [
            DuplicateGroupNames(
                f"Duplicate dependency group names: {normalized} ({', '.join(given)})"
            )
            for normalized, given in names.items()
            if len(given) > 1
        ]
        if errors:
            raise ExceptionGroup("[dependency-groups] data was invalid", errors)

    def lookup(self, group: str) -> tuple[Requirement | DependencyGroupInclude, ...]:
        group = _normalize_name(group)
        errors: list[Exception] = []
        parsed = self._parse_group(group, errors)
        _raise_collected(errors, group)
        return parsed

    def resolve(self, group: str) -> tuple[Requirement, ...]:
        group = _normalize_name(group)
        if group not in self._resolve_cache:
            errors: list[Exception] = []
            self._validate(group, group, [], set(), errors)
            _raise_collected(errors, group)
        return self._resolve(group)

    def _validate(
        self,
        group: str,
        requested_group: str,
        stack: list[str],
        visited: set[str],
        errors: list[Exception],
    ) -> None:
        """Collects parse errors and include cycles; ``stack`` is the include path."""
        visited.add(group)
        stack.append(group)
        for item in self._parse_group(group, errors):
            if isinstance(item, DependencyGroupInclude):
                include = _normalize_name(item.include_group)
                if include in stack:
                    errors.append(
                        CyclicDependencyGroup(
                            requested_group, group, item.include_group
                        )
                    )
                elif include not in visited:
                    self._validate(include, requested_group, stack, visited, errors)
        stack.pop()

    def _resolve(self, group: str) -> tuple[Requirement, ...]:
        """Only for a group that ``_validate`` accepted."""
        if group not in self._resolve_cache:
            resolved: list[Requirement] = []
            for item in self._parsed_groups[group]:
                if isinstance(item, Requirement):
                    resolved.append(item)
                else:
                    resolved += self._resolve(_normalize_name(item.include_group))
            self._resolve_cache[group] = tuple(resolved)
        return self._resolve_cache[group]

    def _parse_group(
        self, group: str, errors: list[Exception]
    ) -> tuple[Requirement | DependencyGroupInclude, ...]:
        """A group with errors is not cached."""
        if group in self._parsed_groups:
            return self._parsed_groups[group]
        if group not in self.dependency_groups:
            errors.append(LookupError(f"Dependency group '{group}' not found"))
            return ()
        raw_group = self.dependency_groups[group]
        if isinstance(raw_group, str):
            errors.append(
                TypeError(
                    f"Dependency group {group!r} contained a string rather than a list."
                )
            )
            return ()
        if not isinstance(raw_group, Sequence):
            errors.append(
                TypeError(f"Dependency group {group!r} is not a sequence type.")
            )
            return ()

        elements: list[Requirement | DependencyGroupInclude] = []
        errors_before = len(errors)
        for item in raw_group:
            if isinstance(item, str):
                try:
                    elements.append(Requirement(item))
                except InvalidRequirement as error:
                    errors.append(error)
            elif not isinstance(item, Mapping):
                errors.append(TypeError(f"Invalid dependency group item: {item!r}"))
            elif tuple(item) != ("include-group",):
                errors.append(
                    InvalidDependencyGroupObject(
                        f"Invalid dependency group item: {item!r}"
                    )
                )
            elif not isinstance(item["include-group"], str):
                errors.append(
                    TypeError(
                        f"Dependency group include-group value is not a string: {item!r}"
                    )
                )
            else:
                elements.append(DependencyGroupInclude(item["include-group"]))

        parsed = tuple(elements)
        if len(errors) == errors_before:
            self._parsed_groups[group] = parsed
        return parsed


def resolve_dependency_groups(
    dependency_groups: Mapping[str, Sequence[str | Mapping[str, str]]], /, *groups: str
) -> tuple[str, ...]:
    resolver = DependencyGroupResolver(dependency_groups)
    return tuple(str(r) for group in groups for r in resolver.resolve(group))
