# ruff: noqa: INP001
"""Writing a lock with Pylock.to_dict and checking one with Pylock.validate."""

from __future__ import annotations

import datetime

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
from packaging.utils import canonicalize_name
from packaging.version import Version

HASHES = {"sha256": "abc123"}
UPLOAD_TIME = datetime.datetime(2025, 1, 25, 11, 30, 10, tzinfo=datetime.timezone.utc)


def test_to_dict_of_minimal_lock_omits_unset_fields() -> None:
    lock = Pylock(lock_version=Version("1.0"), created_by="tool", packages=[])
    assert lock.to_dict() == {
        "lock-version": "1.0",
        "created-by": "tool",
        "packages": [],
    }


def test_to_dict_uses_toml_keys_and_plain_values() -> None:
    lock = Pylock(
        lock_version=Version("1.0"),
        environments=[Marker("sys_platform == 'linux'"), Marker('os_name == "nt"')],
        requires_python=SpecifierSet(">=3.9"),
        extras=[canonicalize_name("feature-a")],
        dependency_groups=["dev", "docs"],
        default_groups=["dev"],
        created_by="tool",
        packages=[
            Package(
                name=canonicalize_name("example"),
                version=Version("1.0.0"),
                marker=Marker("python_version >= '3.9'"),
                requires_python=SpecifierSet(">=3.8"),
                dependencies=[{"name": "other"}],
                index="https://example.com/simple",
                sdist=PackageSdist(
                    name="example-1.0.0.tar.gz",
                    upload_time=UPLOAD_TIME,
                    url="https://example.com/example-1.0.0.tar.gz",
                    size=10,
                    hashes=HASHES,
                ),
                wheels=[
                    PackageWheel(
                        path="wheels/example-1.0.0-py3-none-any.whl",
                        hashes=HASHES,
                    )
                ],
                attestation_identities=[{"kind": "GitHub"}],
                tool={"mytool": {"x": 1}},
            ),
            Package(
                name=canonicalize_name("from-vcs"),
                vcs=PackageVcs(
                    type="git",
                    url="https://example.com/repo.git",
                    requested_revision="main",
                    commit_id="0123456789abcdef",
                    subdirectory="pkg",
                ),
            ),
            Package(
                name=canonicalize_name("from-directory"),
                directory=PackageDirectory(path="./local", editable=False),
            ),
            Package(
                name=canonicalize_name("from-archive"),
                archive=PackageArchive(
                    url="https://example.com/from-archive.zip",
                    size=7,
                    upload_time=UPLOAD_TIME,
                    hashes=HASHES,
                    subdirectory="sub",
                ),
            ),
        ],
        tool={"mytool": {"flag": True}},
    )
    assert lock.to_dict() == {
        "lock-version": "1.0",
        "environments": ['sys_platform == "linux"', 'os_name == "nt"'],
        "requires-python": ">=3.9",
        "extras": ["feature-a"],
        "dependency-groups": ["dev", "docs"],
        "default-groups": ["dev"],
        "created-by": "tool",
        "packages": [
            {
                "name": "example",
                "version": "1.0.0",
                "marker": 'python_version >= "3.9"',
                "requires-python": ">=3.8",
                "dependencies": [{"name": "other"}],
                "index": "https://example.com/simple",
                "sdist": {
                    "name": "example-1.0.0.tar.gz",
                    "upload-time": UPLOAD_TIME,
                    "url": "https://example.com/example-1.0.0.tar.gz",
                    "size": 10,
                    "hashes": {"sha256": "abc123"},
                },
                "wheels": [
                    {
                        "path": "wheels/example-1.0.0-py3-none-any.whl",
                        "hashes": {"sha256": "abc123"},
                    }
                ],
                "attestation-identities": [{"kind": "GitHub"}],
                "tool": {"mytool": {"x": 1}},
            },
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
                "directory": {"path": "./local", "editable": False},
            },
            {
                "name": "from-archive",
                "archive": {
                    "url": "https://example.com/from-archive.zip",
                    "size": 7,
                    "upload-time": UPLOAD_TIME,
                    "hashes": {"sha256": "abc123"},
                    "subdirectory": "sub",
                },
            },
        ],
        "tool": {"mytool": {"flag": True}},
    }


def test_to_dict_keeps_false_zero_and_empty_values() -> None:
    lock = Pylock(
        lock_version=Version("1.0"),
        environments=[],
        extras=[],
        created_by="",
        packages=[
            Package(
                name=canonicalize_name("a"),
                directory=PackageDirectory(path="", editable=False),
                wheels=[],
            ),
            Package(
                name=canonicalize_name("b"),
                archive=PackageArchive(path="b.zip", size=0, hashes={}),
            ),
        ],
    )
    assert lock.to_dict() == {
        "lock-version": "1.0",
        "environments": [],
        "extras": [],
        "created-by": "",
        "packages": [
            {"name": "a", "directory": {"path": "", "editable": False}, "wheels": []},
            {"name": "b", "archive": {"path": "b.zip", "size": 0, "hashes": {}}},
        ],
    }


def test_from_dict_and_to_dict_round_trip() -> None:
    data = {
        "lock-version": "1.0",
        "environments": ['sys_platform == "linux"'],
        "requires-python": ">=3.9",
        "extras": ["feature-a"],
        "dependency-groups": ["dev"],
        "default-groups": ["dev"],
        "created-by": "tool",
        "packages": [
            {
                "name": "example",
                "version": "1.0",
                "marker": '"dev" in dependency_groups',
                "wheels": [
                    {
                        "name": "example-1.0-py3-none-any.whl",
                        "upload-time": UPLOAD_TIME,
                        "url": "https://example.com/example-1.0-py3-none-any.whl",
                        "size": 20,
                        "hashes": {"sha256": "abc123"},
                    }
                ],
            },
            {
                "name": "local",
                "directory": {"path": ".", "editable": True},
            },
        ],
        "tool": {"mytool": {"a": [1, 2]}},
    }
    lock = Pylock.from_dict(data)
    written = lock.to_dict()
    assert written == data
    assert Pylock.from_dict(written) == lock
    assert Pylock.from_dict(written).to_dict() == written


def test_to_dict_twice_gives_equal_results() -> None:
    lock = Pylock(
        lock_version=Version("1.0"),
        created_by="tool",
        packages=[
            Package(name=canonicalize_name("a"), directory=PackageDirectory(path="."))
        ],
    )
    expected = {
        "lock-version": "1.0",
        "created-by": "tool",
        "packages": [{"name": "a", "directory": {"path": "."}}],
    }
    assert lock.to_dict() == expected
    assert lock.to_dict() == expected


def test_validate_accepts_a_valid_lock_and_can_be_repeated() -> None:
    lock = Pylock(
        lock_version=Version("1.0"),
        created_by="tool",
        packages=[
            Package(
                name=canonicalize_name("example"),
                version=Version("1.0"),
                sdist=PackageSdist(path="example-1.0.tar.gz", hashes=HASHES),
                wheels=[
                    PackageWheel(path="example-1.0-py3-none-any.whl", hashes=HASHES)
                ],
            )
        ],
    )
    before = lock.to_dict()
    assert lock.validate() is None
    assert lock.validate() is None
    assert lock.to_dict() == before


def invalid_lock_message(lock: Pylock) -> str:
    with pytest.raises(PylockValidationError) as exc_info:
        lock.validate()
    return str(exc_info.value)


def lock_of(*packages: Package) -> Pylock:
    return Pylock(
        lock_version=Version("1.0"), created_by="tool", packages=list(packages)
    )


def test_validate_rejects_package_without_any_source() -> None:
    lock = lock_of(Package(name=canonicalize_name("example")))
    assert invalid_lock_message(lock) == (
        "Exactly one of vcs, directory, archive must be set "
        "if sdist and wheels are not set in 'packages[0]'"
    )


def test_validate_rejects_two_direct_sources() -> None:
    lock = lock_of(
        Package(name=canonicalize_name("ok"), directory=PackageDirectory(path=".")),
        Package(
            name=canonicalize_name("example"),
            directory=PackageDirectory(path="."),
            vcs=PackageVcs(type="git", url="u", commit_id="c"),
        ),
    )
    assert invalid_lock_message(lock) == (
        "Exactly one of vcs, directory, archive must be set "
        "if sdist and wheels are not set in 'packages[1]'"
    )


def test_validate_rejects_distribution_together_with_direct_source() -> None:
    lock = lock_of(
        Package(
            name=canonicalize_name("example"),
            directory=PackageDirectory(path="."),
            sdist=PackageSdist(path="example-1.0.tar.gz", hashes=HASHES),
        )
    )
    assert invalid_lock_message(lock) == (
        "None of vcs, directory, archive must be set "
        "if sdist or wheels are set in 'packages[0]'"
    )


def test_validate_rejects_empty_hashes_and_missing_location() -> None:
    lock = lock_of(
        Package(
            name=canonicalize_name("example"),
            archive=PackageArchive(path="example.zip", hashes={}),
        )
    )
    assert invalid_lock_message(lock) == (
        "At least one hash must be provided in 'packages[0].archive.hashes'"
    )
    lock = lock_of(
        Package(
            name=canonicalize_name("example"),
            vcs=PackageVcs(type="git", commit_id="c"),
        )
    )
    assert invalid_lock_message(lock) == (
        "path or url must be provided in 'packages[0].vcs'"
    )


def test_validate_rejects_inconsistent_file_names() -> None:
    lock = lock_of(
        Package(
            name=canonicalize_name("example"),
            version=Version("1.0"),
            wheels=[PackageWheel(path="example-2.0-py3-none-any.whl", hashes=HASHES)],
        )
    )
    assert invalid_lock_message(lock) == (
        "Version in 'example-2.0-py3-none-any.whl' is not consistent with "
        "package version '1.0' in 'packages[0].wheels[0]'"
    )
    lock = lock_of(
        Package(
            name=canonicalize_name("example"),
            sdist=PackageSdist(path="other-1.0.tar.gz", hashes=HASHES),
        )
    )
    assert invalid_lock_message(lock) == (
        "Name in 'other-1.0.tar.gz' is not consistent with "
        "package name 'example' in 'packages[0].sdist'"
    )
    lock = lock_of(
        Package(
            name=canonicalize_name("example"),
            wheels=[PackageWheel(path="example-1.0.zip", hashes=HASHES)],
        )
    )
    assert invalid_lock_message(lock) == (
        "Invalid wheel filename 'example-1.0.zip' in 'packages[0].wheels[0]'"
    )


@pytest.mark.parametrize("version", ["0.9", "2.0"])
def test_validate_rejects_unsupported_lock_version(version: str) -> None:
    lock = Pylock(lock_version=Version(version), created_by="tool", packages=[])
    with pytest.raises(PylockUnsupportedVersionError) as exc_info:
        lock.validate()
    assert str(exc_info.value) == f"pylock version {version} is not supported"


def test_validate_fails_again_on_the_same_invalid_lock() -> None:
    lock = lock_of(Package(name=canonicalize_name("example")))
    first = invalid_lock_message(lock)
    second = invalid_lock_message(lock)
    assert first == second
    assert first.endswith(" in 'packages[0]'")
    assert lock.to_dict() == {
        "lock-version": "1.0",
        "created-by": "tool",
        "packages": [{"name": "example"}],
    }
