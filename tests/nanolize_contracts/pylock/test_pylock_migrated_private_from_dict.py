# ruff: noqa: INP001
"""Checks of the nested ``_from_dict`` validations, reached through Pylock.from_dict.

The vcs, wheel and package tables are given to the public ``Pylock.from_dict``
as part of a lock file, so the reported error names where the table stands in it.
"""

from __future__ import annotations

from typing import Any

import pytest

from packaging.pylock import Pylock, PylockValidationError


def test_pylock_invalid_vcs() -> None:
    data = {
        "lock-version": "1.0",
        "created-by": "pip",
        "packages": [
            {
                "name": "example",
                "vcs": {"type": "git", "commit-id": "f" * 40},
            },
        ],
    }
    with pytest.raises(PylockValidationError) as exc_info:
        Pylock.from_dict(data)
    assert str(exc_info.value) == "path or url must be provided in 'packages[0].vcs'"


@pytest.mark.parametrize(
    ("hashes", "expected_error"),
    [
        (
            {
                "sha256": "f" * 40,
                "md5": 1,
            },
            "Hash values must be strings in 'packages[0].wheels[0].hashes'",
        ),
        (
            {},
            "At least one hash must be provided in 'packages[0].wheels[0].hashes'",
        ),
        (
            "sha256:...",
            "Unexpected type str (expected Mapping) in 'packages[0].wheels[0].hashes'",
        ),
    ],
)
def test_hash_validation(hashes: dict[str, Any], expected_error: str) -> None:
    data = {
        "lock-version": "1.0",
        "created-by": "pip",
        "packages": [
            {
                "name": "example",
                "wheels": [
                    dict(
                        name="example-1.0-py3-none-any.whl",
                        upload_time=None,
                        url="https://example.com/example-1.0-py3-none-any.whl",
                        path=None,
                        size=None,
                        hashes=hashes,
                    ),
                ],
            },
        ],
    }
    with pytest.raises(PylockValidationError) as exc_info:
        Pylock.from_dict(data)
    assert str(exc_info.value) == expected_error


def test_package_name_validation() -> None:
    data = {
        "lock-version": "1.0",
        "created-by": "pip",
        "packages": [{"name": "Example"}],
    }
    with pytest.raises(PylockValidationError) as exc_info:
        Pylock.from_dict(data)
    assert str(exc_info.value) == (
        "Name 'Example' is not normalized in 'packages[0].name'"
    )
