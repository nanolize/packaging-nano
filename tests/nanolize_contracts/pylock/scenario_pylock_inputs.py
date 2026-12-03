# ruff: noqa: INP001
"""Inputs of Pylock.from_dict, Pylock.select and is_valid_pylock_path."""

from __future__ import annotations

import logging
from pathlib import PurePosixPath
from typing import Any

from packaging.pylock import Pylock, is_valid_pylock_path
from packaging.tags import Tag

HASHES = {"sha256": "abc123"}


def lock_data(*packages: dict[str, Any], **extra: object) -> dict[str, Any]:
    data: dict[str, Any] = {
        "lock-version": "1.0",
        "created-by": "tool",
        "packages": list(packages),
    }
    data.update(extra)
    return data


class Records(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.seen: list[tuple[str, str]] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.seen.append((record.levelname, record.getMessage()))


def logged_for_version(version: str) -> list[Any]:
    handler = Records()
    root = logging.getLogger()
    root.addHandler(handler)
    try:
        lock = Pylock.from_dict(lock_data(**{"lock-version": version}))
    finally:
        root.removeHandler(handler)
    return [dict(lock.to_dict()), handler.seen]


def scenario_lock_version_1_1_logs_minor_version_warning() -> list[Any]:
    return logged_for_version("1.1")


def scenario_lock_version_1_0_logs_nothing() -> list[Any]:
    return logged_for_version("1.0")


def scenario_lock_version_2_0_dev0_is_below_2() -> list[Any]:
    return logged_for_version("2.0.dev0")


def scenario_lock_version_with_epoch() -> object:
    return Pylock.from_dict(lock_data(**{"lock-version": "1!1.0"}))


def scenario_lock_version_not_a_version() -> object:
    return Pylock.from_dict(lock_data(**{"lock-version": "one"}))


def scenario_wheel_file_name_with_wrong_version() -> object:
    return Pylock.from_dict(
        lock_data(
            {
                "name": "example",
                "version": "1.0",
                "wheels": [{"path": "example-2.0-py3-none-any.whl", "hashes": HASHES}],
            }
        )
    )


def scenario_sdist_file_name_not_an_sdist() -> object:
    return Pylock.from_dict(
        lock_data(
            {"name": "example", "sdist": {"path": "example.zip", "hashes": HASHES}}
        )
    )


def scenario_package_with_directory_and_archive() -> object:
    return Pylock.from_dict(
        lock_data(
            {
                "name": "example",
                "directory": {"path": "."},
                "archive": {"path": "example.zip", "hashes": HASHES},
            }
        )
    )


def scenario_select_wheel_with_compressed_tag_set() -> list[str]:
    lock = Pylock.from_dict(
        lock_data(
            {
                "name": "example",
                "wheels": [
                    {"path": "example-1.0-py2.py3-none-any.whl", "hashes": HASHES},
                    {
                        "path": "example-1.0-cp312-abi3-linux_x86_64.whl",
                        "hashes": HASHES,
                    },
                ],
            }
        )
    )
    tags = [Tag("cp312", "abi3", "linux_x86_64"), Tag("py3", "none", "any")]
    environment: Any = {"python_full_version": "3.12.1"}
    return [
        str(dist.path) for _, dist in lock.select(environment=environment, tags=tags)
    ]


def scenario_select_python_prerelease_against_requires_python() -> list[str]:
    lock = Pylock.from_dict(
        lock_data(
            {"name": "example", "directory": {"path": "."}},
            **{"requires-python": ">=3.14"},
        )
    )
    environment: Any = {"python_full_version": "3.14.0rc1"}
    pairs = lock.select(environment=environment, tags=[])
    return [package.name for package, _ in pairs]


def scenario_select_python_full_version_with_plus_suffix() -> list[str]:
    lock = Pylock.from_dict(
        lock_data(
            {"name": "example", "directory": {"path": "."}},
            **{"requires-python": ">=3.13"},
        )
    )
    environment: Any = {"python_full_version": "3.13.0+"}
    pairs = lock.select(environment=environment, tags=[])
    return [package.name for package, _ in pairs]


def scenario_valid_pylock_path_names() -> list[bool]:
    names = ["pylock.toml", "pylock.1.toml", "pylock. .toml", "pylock.toml.toml", ""]
    return [is_valid_pylock_path(PurePosixPath(name)) for name in names]
