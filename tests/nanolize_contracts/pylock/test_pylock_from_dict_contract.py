# ruff: noqa: INP001
"""Reading a pylock TOML dictionary with Pylock.from_dict."""

from __future__ import annotations

import datetime
import types
from typing import Any

import pytest

from packaging.markers import Marker
from packaging.pylock import (
    Package,
    PackageArchive,
    PackageDirectory,
    PackageSdist,
    PackageVcs,
    PackageWheel,
    Pylock,
    PylockUnsupportedVersionError,
    PylockValidationError,
)
from packaging.specifiers import SpecifierSet
from packaging.version import Version

HASHES = {"sha256": "abc123"}
UPLOAD_TIME = datetime.datetime(2025, 1, 25, 11, 30, 10, tzinfo=datetime.timezone.utc)


def lock_data(*packages: dict[str, Any], **extra: object) -> dict[str, Any]:
    data: dict[str, Any] = {
        "lock-version": "1.0",
        "created-by": "pip",
        "packages": list(packages),
    }
    data.update(extra)
    return data


def error_of(data: dict[str, Any]) -> str:
    with pytest.raises(PylockValidationError) as exc_info:
        Pylock.from_dict(data)
    return str(exc_info.value)


def test_minimal_lock_has_required_fields_and_no_optional_ones() -> None:
    lock = Pylock.from_dict(lock_data())
    assert isinstance(lock, Pylock)
    assert lock.lock_version == Version("1.0")
    assert lock.created_by == "pip"
    assert list(lock.packages) == []
    assert lock.environments is None
    assert lock.requires_python is None
    assert lock.extras is None
    assert lock.dependency_groups is None
    assert lock.default_groups is None
    assert lock.tool is None


def test_top_level_fields_are_converted() -> None:
    lock = Pylock.from_dict(
        lock_data(
            **{
                "environments": ['sys_platform == "linux"', 'os_name == "nt"'],
                "requires-python": ">=3.9",
                "extras": ["feature-a", "feature-b"],
                "dependency-groups": ["dev", "docs"],
                "default-groups": ["dev"],
                "tool": {"mytool": {"flag": True}},
            }
        )
    )
    assert lock.environments is not None
    assert list(lock.environments) == [
        Marker('sys_platform == "linux"'),
        Marker('os_name == "nt"'),
    ]
    assert lock.requires_python == SpecifierSet(">=3.9")
    assert lock.extras is not None
    assert list(lock.extras) == ["feature-a", "feature-b"]
    assert lock.dependency_groups is not None
    assert list(lock.dependency_groups) == ["dev", "docs"]
    assert lock.default_groups is not None
    assert list(lock.default_groups) == ["dev"]
    assert lock.tool == {"mytool": {"flag": True}}


def test_package_with_wheels_and_sdist_is_converted() -> None:
    lock = Pylock.from_dict(
        lock_data(
            {
                "name": "example",
                "version": "1.0",
                "marker": 'python_version >= "3.9"',
                "requires-python": ">=3.8",
                "dependencies": [{"name": "other"}],
                "index": "https://example.com/simple",
                "sdist": {
                    "name": "example-1.0.tar.gz",
                    "upload-time": UPLOAD_TIME,
                    "url": "https://example.com/example-1.0.tar.gz",
                    "size": 10,
                    "hashes": HASHES,
                },
                "wheels": [
                    {
                        "name": "example-1.0-py3-none-any.whl",
                        "upload-time": UPLOAD_TIME,
                        "path": "./wheels/example-1.0-py3-none-any.whl",
                        "size": 20,
                        "hashes": {"sha256": "def456", "md5": "0f"},
                    },
                ],
                "attestation-identities": [{"kind": "GitHub", "repository": "a/b"}],
                "tool": {"mytool": {"x": 1}},
            }
        )
    )
    assert len(lock.packages) == 1
    package = lock.packages[0]
    assert isinstance(package, Package)
    assert package.name == "example"
    assert package.version == Version("1.0")
    assert package.marker == Marker('python_version >= "3.9"')
    assert package.requires_python == SpecifierSet(">=3.8")
    assert package.dependencies is not None
    assert list(package.dependencies) == [{"name": "other"}]
    assert package.index == "https://example.com/simple"
    assert package.vcs is None
    assert package.directory is None
    assert package.archive is None
    assert package.sdist == PackageSdist(
        name="example-1.0.tar.gz",
        upload_time=UPLOAD_TIME,
        url="https://example.com/example-1.0.tar.gz",
        size=10,
        hashes=HASHES,
    )
    assert package.wheels is not None
    assert list(package.wheels) == [
        PackageWheel(
            name="example-1.0-py3-none-any.whl",
            upload_time=UPLOAD_TIME,
            path="./wheels/example-1.0-py3-none-any.whl",
            size=20,
            hashes={"sha256": "def456", "md5": "0f"},
        )
    ]
    assert package.attestation_identities is not None
    assert list(package.attestation_identities) == [
        {"kind": "GitHub", "repository": "a/b"}
    ]
    assert package.tool == {"mytool": {"x": 1}}


def test_direct_sources_are_converted() -> None:
    lock = Pylock.from_dict(
        lock_data(
            {
                "name": "from-vcs",
                "vcs": {
                    "type": "git",
                    "url": "https://example.com/repo.git",
                    "requested-revision": "main",
                    "commit-id": "0123456789abcdef",
                    "subdirectory": "pkg",
                },
            },
            {
                "name": "from-directory",
                "directory": {"path": "./local", "editable": True},
            },
            {
                "name": "from-archive",
                "archive": {
                    "path": "archives/from-archive.zip",
                    "size": 7,
                    "upload-time": UPLOAD_TIME,
                    "hashes": HASHES,
                    "subdirectory": "sub",
                },
            },
        )
    )
    assert [package.name for package in lock.packages] == [
        "from-vcs",
        "from-directory",
        "from-archive",
    ]
    assert lock.packages[0].vcs == PackageVcs(
        type="git",
        url="https://example.com/repo.git",
        requested_revision="main",
        commit_id="0123456789abcdef",
        subdirectory="pkg",
    )
    assert lock.packages[1].directory == PackageDirectory(
        path="./local", editable=True
    )
    assert lock.packages[2].archive == PackageArchive(
        path="archives/from-archive.zip",
        size=7,
        upload_time=UPLOAD_TIME,
        hashes=HASHES,
        subdirectory="sub",
    )
    assert lock.packages[0].version is None
    assert lock.packages[0].sdist is None
    assert lock.packages[0].wheels is None


def test_unknown_keys_are_ignored() -> None:
    lock = Pylock.from_dict(
        lock_data(
            {"name": "example", "directory": {"path": ".", "color": "red"}, "x": 1},
            unknown="value",
        )
    )
    assert lock == Pylock.from_dict(
        lock_data({"name": "example", "directory": {"path": "."}})
    )
    assert lock.to_dict() == {
        "lock-version": "1.0",
        "created-by": "pip",
        "packages": [{"name": "example", "directory": {"path": "."}}],
    }


def test_read_only_mapping_and_tuple_of_packages_are_accepted() -> None:
    data = types.MappingProxyType(
        {
            "lock-version": "1.0",
            "created-by": "pip",
            "packages": (
                types.MappingProxyType(
                    {
                        "name": "example",
                        "directory": types.MappingProxyType({"path": "."}),
                    }
                ),
            ),
        }
    )
    lock = Pylock.from_dict(data)
    assert len(lock.packages) == 1
    assert lock.packages[0].name == "example"
    assert lock.packages[0].directory == PackageDirectory(path=".")


@pytest.mark.parametrize("version", ["1", "1.0", "1.0.0", "v1.0"])
def test_supported_lock_versions(version: str) -> None:
    lock = Pylock.from_dict(lock_data(**{"lock-version": version}))
    assert lock.lock_version == Version(version)
    assert lock.to_dict()["lock-version"] == str(Version(version))


@pytest.mark.parametrize("version", ["0", "0.9", "1.0.dev1", "1.0a1", "2", "2.0", "3"])
def test_unsupported_lock_versions(version: str) -> None:
    with pytest.raises(PylockUnsupportedVersionError) as exc_info:
        Pylock.from_dict(lock_data(**{"lock-version": version}))
    assert str(exc_info.value) == f"pylock version {version} is not supported"
    assert isinstance(exc_info.value, PylockValidationError)


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        ({}, "Missing required value in 'lock-version'"),
        (
            {"lock-version": None, "created-by": "pip", "packages": []},
            "Missing required value in 'lock-version'",
        ),
        (
            {"lock-version": "1.0", "packages": []},
            "Missing required value in 'created-by'",
        ),
        (
            {"lock-version": "1.0", "created-by": "pip"},
            "Missing required value in 'packages'",
        ),
        (
            lock_data({"directory": {"path": "."}}),
            "Missing required value in 'packages[0].name'",
        ),
        (
            lock_data({"name": "a", "vcs": {"commit-id": "f", "url": "u"}}),
            "Missing required value in 'packages[0].vcs.type'",
        ),
        (
            lock_data({"name": "a", "vcs": {"type": "git", "url": "u"}}),
            "Missing required value in 'packages[0].vcs.commit-id'",
        ),
        (
            lock_data({"name": "a", "directory": {}}),
            "Missing required value in 'packages[0].directory.path'",
        ),
        (
            lock_data({"name": "a", "archive": {"url": "u"}}),
            "Missing required value in 'packages[0].archive.hashes'",
        ),
        (
            lock_data(
                {"name": "a", "directory": {"path": "."}},
                {
                    "name": "b",
                    "directory": {"path": "."},
                    "attestation-identities": [{"kind": "x"}, {"other": "y"}],
                },
            ),
            "Missing required value in 'packages[1].attestation-identities[1].kind'",
        ),
    ],
)
def test_missing_required_values(data: dict[str, Any], expected: str) -> None:
    assert error_of(data) == expected


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (
            {"lock-version": 1.0, "created-by": "pip", "packages": []},
            "Unexpected type float (expected str) in 'lock-version'",
        ),
        (
            {"lock-version": "1.0", "created-by": 1, "packages": []},
            "Unexpected type int (expected str) in 'created-by'",
        ),
        (
            {"lock-version": "1.0", "created-by": "pip", "packages": "abc"},
            "Unexpected type str (expected Sequence) in 'packages'",
        ),
        (
            lock_data(extras="abc"),
            "Unexpected type str (expected Sequence) in 'extras'",
        ),
        (
            lock_data(extras=[1]),
            "Unexpected type int (expected str) in 'extras[0]'",
        ),
        (
            lock_data(**{"dependency-groups": b"abc"}),
            "Unexpected type bytes (expected Sequence) in 'dependency-groups'",
        ),
        (
            lock_data(**{"default-groups": ["a", 2]}),
            "Unexpected type int (expected str) in 'default-groups[1]'",
        ),
        (
            lock_data(tool=[]),
            "Unexpected type list (expected Mapping) in 'tool'",
        ),
        (
            lock_data({"name": "a", "index": 3, "directory": {"path": "."}}),
            "Unexpected type int (expected str) in 'packages[0].index'",
        ),
        (
            lock_data({"name": "a", "tool": "x", "directory": {"path": "."}}),
            "Unexpected type str (expected Mapping) in 'packages[0].tool'",
        ),
        (
            lock_data(
                {"name": "a", "dependencies": {"name": "b"}, "directory": {"path": "."}}
            ),
            "Unexpected type dict (expected Sequence) in 'packages[0].dependencies'",
        ),
        (
            lock_data({"name": "a", "dependencies": ["b"], "directory": {"path": "."}}),
            "Unexpected type str (expected Mapping) in 'packages[0].dependencies[0]'",
        ),
        (
            lock_data({"name": "a", "wheels": {"name": "b"}}),
            "Unexpected type dict (expected Sequence) in 'packages[0].wheels'",
        ),
        (
            lock_data({"name": "a", "wheels": ["b"]}),
            "Unexpected type str (expected Mapping) in 'packages[0].wheels[0]'",
        ),
        (
            lock_data({"name": "a", "directory": {"path": ".", "editable": "yes"}}),
            "Unexpected type str (expected bool) in 'packages[0].directory.editable'",
        ),
        (
            lock_data({"name": "a", "directory": {"path": ".", "editable": 1}}),
            "Unexpected type int (expected bool) in 'packages[0].directory.editable'",
        ),
        (
            lock_data(
                {"name": "a", "archive": {"url": "u", "hashes": HASHES, "size": "1"}}
            ),
            "Unexpected type str (expected int) in 'packages[0].archive.size'",
        ),
        (
            lock_data(
                {"name": "a", "archive": {"url": "u", "hashes": HASHES, "size": True}}
            ),
            "Unexpected type bool (expected int) in 'packages[0].archive.size'",
        ),
        (
            lock_data(
                {
                    "name": "a",
                    "archive": {"url": "u", "hashes": HASHES, "upload-time": "2025"},
                }
            ),
            "Unexpected type str (expected datetime) "
            "in 'packages[0].archive.upload-time'",
        ),
    ],
)
def test_unexpected_types(data: dict[str, Any], expected: str) -> None:
    assert error_of(data) == expected


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (
            lock_data(
                {"name": "a", "directory": {"path": "."}},
                {"name": "B", "directory": {"path": "."}},
            ),
            "Name 'B' is not normalized in 'packages[1].name'",
        ),
        (
            lock_data({"name": "a", "vcs": {"type": "git", "commit-id": "c"}}),
            "path or url must be provided in 'packages[0].vcs'",
        ),
        (
            lock_data(
                {"name": "a", "vcs": {"type": "git", "commit-id": "c", "url": ""}}
            ),
            "path or url must be provided in 'packages[0].vcs'",
        ),
        (
            lock_data({"name": "a", "archive": {"hashes": HASHES}}),
            "path or url must be provided in 'packages[0].archive'",
        ),
        (
            lock_data(
                {"name": "a", "sdist": {"name": "a-1.0.tar.gz", "hashes": HASHES}}
            ),
            "path or url must be provided in 'packages[0].sdist'",
        ),
        (
            lock_data({"name": "a", "archive": {"path": "a.zip", "hashes": {}}}),
            "At least one hash must be provided in 'packages[0].archive.hashes'",
        ),
        (
            lock_data(
                {"name": "a", "sdist": {"path": "a-1.tar.gz", "hashes": {"md5": 1}}}
            ),
            "Hash values must be strings in 'packages[0].sdist.hashes'",
        ),
        (
            lock_data({"name": "a", "wheels": []}),
            "Exactly one of vcs, directory, archive must be set "
            "if sdist and wheels are not set in 'packages[0]'",
        ),
        (
            lock_data(
                {
                    "name": "a",
                    "vcs": {"type": "git", "url": "u", "commit-id": "c"},
                    "sdist": {"path": "a-1.0.tar.gz", "hashes": HASHES},
                }
            ),
            "None of vcs, directory, archive must be set "
            "if sdist or wheels are set in 'packages[0]'",
        ),
        (
            lock_data(
                {
                    "name": "foo",
                    "wheels": [
                        {"path": "foo-1-py3-none-any.whl", "hashes": HASHES},
                        {"path": "bar-1-py3-none-any.whl", "hashes": HASHES},
                    ],
                }
            ),
            "Name in 'bar-1-py3-none-any.whl' is not consistent with "
            "package name 'foo' in 'packages[0].wheels[1]'",
        ),
        (
            lock_data({"name": "a", "version": "x.y", "directory": {"path": "."}}),
            "Invalid version: 'x.y' in 'packages[0].version'",
        ),
        (
            lock_data(
                {"name": "a", "requires-python": "nope", "directory": {"path": "."}}
            ),
            "Invalid specifier: 'nope' in 'packages[0].requires-python'",
        ),
        (
            lock_data(**{"requires-python": "nope"}),
            "Invalid specifier: 'nope' in 'requires-python'",
        ),
    ],
)
def test_invalid_values(data: dict[str, Any], expected: str) -> None:
    assert error_of(data) == expected


def test_invalid_marker_is_reported_with_its_place() -> None:
    message = error_of(
        lock_data({"name": "a", "marker": "nope", "directory": {"path": "."}})
    )
    assert message.endswith(" in 'packages[0].marker'")
    message = error_of(lock_data(environments=['os_name == "nt"', "bad"]))
    assert message.endswith(" in 'environments[1]'")


def test_empty_wheels_with_a_direct_source_is_a_direct_package() -> None:
    lock = Pylock.from_dict(
        lock_data({"name": "a", "wheels": [], "directory": {"path": "."}})
    )
    package = lock.packages[0]
    assert package.wheels is not None
    assert list(package.wheels) == []
    assert package.directory == PackageDirectory(path=".")
    assert package.is_direct is True


def test_wheel_and_sdist_names_are_compared_normalized() -> None:
    lock = Pylock.from_dict(
        lock_data(
            {
                "name": "foo-bar",
                "version": "1.0",
                "sdist": {"path": "dist/foo_bar-1.tar.gz", "hashes": HASHES},
                "wheels": [
                    {
                        "url": "https://example.com/f/Foo_Bar-1.0.0-py3-none-any.whl",
                        "hashes": HASHES,
                    },
                ],
            }
        )
    )
    package = lock.packages[0]
    assert package.sdist is not None
    assert package.sdist.filename == "foo_bar-1.tar.gz"
    assert package.wheels is not None
    assert package.wheels[0].filename == "Foo_Bar-1.0.0-py3-none-any.whl"
    assert package.is_direct is False


def test_same_data_gives_equal_locks_and_failure_leaves_data_usable() -> None:
    data = lock_data({"name": "a", "directory": {"path": "."}})
    first = Pylock.from_dict(data)
    broken = dict(data, packages=[{"name": "a"}])
    assert error_of(broken) == (
        "Exactly one of vcs, directory, archive must be set "
        "if sdist and wheels are not set in 'packages[0]'"
    )
    second = Pylock.from_dict(data)
    assert first == second
    assert data == lock_data({"name": "a", "directory": {"path": "."}})
