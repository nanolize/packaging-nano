# ruff: noqa: INP001
"""Lock file names, the validation error, file names of distributions, is_direct."""

from __future__ import annotations

from pathlib import Path, PurePosixPath, PureWindowsPath

import pytest

from packaging.pylock import (
    Package,
    PackageArchive,
    PackageDirectory,
    PackageSdist,
    PackageVcs,
    PackageWheel,
    PylockSelectError,
    PylockUnsupportedVersionError,
    PylockValidationError,
    is_valid_pylock_path,
)
from packaging.utils import canonicalize_name

HASHES = {"sha256": "abc123"}


@pytest.mark.parametrize(
    ("file_name", "valid"),
    [
        ("pylock.toml", True),
        ("pylock.dev.toml", True),
        ("pylock.-.toml", True),
        ("pylock.a_b-c.toml", True),
        ("some/dir/pylock.toml", True),
        ("some/dir/pylock.dev.toml", True),
        ("pylock.a.b.toml", False),
        ("pylock..toml", False),
        ("Pylock.toml", False),
        ("pylock.TOML", False),
        ("pylock.toml.bak", False),
        ("xpylock.toml", False),
        ("pylock", False),
        ("pylock.json", False),
        ("pylock.dev.toml/other.toml", False),
        ("pyproject.toml", False),
    ],
)
def test_is_valid_pylock_path(file_name: str, valid: bool) -> None:
    assert is_valid_pylock_path(Path(file_name)) is valid
    assert is_valid_pylock_path(PurePosixPath(file_name)) is valid


def test_is_valid_pylock_path_looks_at_the_last_component_only() -> None:
    assert is_valid_pylock_path(PureWindowsPath("C:\\work\\pylock.win.toml")) is True
    assert is_valid_pylock_path(PurePosixPath("C:\\work\\pylock.win.toml")) is False
    assert is_valid_pylock_path(PurePosixPath("pylock.toml/")) is True
    assert is_valid_pylock_path(PurePosixPath("pylock.toml") / "sub") is False


def test_validation_error_without_context() -> None:
    error = PylockValidationError("something is wrong")
    assert str(error) == "something is wrong"
    assert isinstance(error, Exception)


def test_validation_error_with_context() -> None:
    error = PylockValidationError("something is wrong", context="packages[0]")
    assert str(error) == "something is wrong in 'packages[0]'"


def test_validation_error_with_empty_context_reads_like_none() -> None:
    assert str(PylockValidationError("something is wrong", context="")) == (
        "something is wrong"
    )


def test_validation_error_from_another_exception() -> None:
    assert str(PylockValidationError(ValueError("bad value"))) == "bad value"
    assert str(PylockValidationError(ValueError("bad value"), context="size")) == (
        "bad value in 'size'"
    )


def test_validation_error_nests_contexts_outermost_first() -> None:
    inner = PylockValidationError("boom", context="hashes")
    middle = PylockValidationError(inner, context="wheels[2]")
    outer = PylockValidationError(middle, context="packages[1]")
    assert str(inner) == "boom in 'hashes'"
    assert str(middle) == "boom in 'wheels[2].hashes'"
    assert str(outer) == "boom in 'packages[1].wheels[2].hashes'"


def test_validation_error_wrapping_keeps_the_only_context() -> None:
    with_context = PylockValidationError("boom", context="hashes")
    without_context = PylockValidationError("boom")
    assert str(PylockValidationError(with_context)) == "boom in 'hashes'"
    assert str(PylockValidationError(without_context, context="sdist")) == (
        "boom in 'sdist'"
    )
    assert str(PylockValidationError(without_context)) == "boom"


def test_error_classes_relate_as_documented() -> None:
    error = PylockUnsupportedVersionError("pylock version 3 is not supported")
    assert isinstance(error, PylockValidationError)
    assert str(error) == "pylock version 3 is not supported"
    assert str(PylockUnsupportedVersionError("no", context="lock-version")) == (
        "no in 'lock-version'"
    )
    assert issubclass(PylockSelectError, Exception)
    assert not issubclass(PylockSelectError, PylockValidationError)
    assert not issubclass(PylockValidationError, PylockSelectError)
    with pytest.raises(PylockValidationError) as exc_info:
        raise PylockUnsupportedVersionError("unsupported", context="lock-version")
    assert str(exc_info.value) == "unsupported in 'lock-version'"


@pytest.mark.parametrize(
    ("name", "path", "url", "expected"),
    [
        ("a-1.0.whl", "dir/other.whl", "https://e.com/third.whl", "a-1.0.whl"),
        (None, "dir/b-1.0.whl", "https://e.com/third.whl", "b-1.0.whl"),
        (None, None, "https://e.com/x/c-1.0.whl", "c-1.0.whl"),
        ("", "dir/d-1.0.whl", None, "d-1.0.whl"),
        (None, "", "https://e.com/x/e-1.0.whl", "e-1.0.whl"),
        (None, "dir\\sub\\f-1.0.whl", None, "f-1.0.whl"),
        (None, "dir\\sub/g-1.0.whl", None, "g-1.0.whl"),
        (None, "dir/sub\\h-1.0.whl", None, "h-1.0.whl"),
        (None, "i-1.0.whl", None, "i-1.0.whl"),
        (None, None, "https://e.com/x/j-1.0.whl?token=1#sha256=0", "j-1.0.whl"),
        (None, None, "k-1.0.whl", "k-1.0.whl"),
    ],
)
def test_wheel_and_sdist_filename_take_name_then_path_then_url(
    name: str | None, path: str | None, url: str | None, expected: str
) -> None:
    wheel = PackageWheel(name=name, path=path, url=url, hashes=HASHES)
    sdist = PackageSdist(name=name, path=path, url=url, hashes=HASHES)
    assert wheel.filename == expected
    assert sdist.filename == expected


def test_filename_decodes_percent_escapes_of_a_url() -> None:
    wheel = PackageWheel(
        url="https://e.com/x/j-1.0%2Blocal-py3-none-any.whl?q=1", hashes=HASHES
    )
    assert wheel.filename == "j-1.0+local-py3-none-any.whl"
    sdist = PackageSdist(url="file:///tmp/my%20dir/j-1.0.tar.gz", hashes=HASHES)
    assert sdist.filename == "j-1.0.tar.gz"
    assert PackageSdist(path="./dist/j-1.0%2B1.tar.gz", hashes=HASHES).filename == (
        "j-1.0%2B1.tar.gz"
    )


def test_filename_cannot_be_determined() -> None:
    with pytest.raises(PylockValidationError) as exc_info:
        _ = PackageWheel(hashes=HASHES).filename
    assert str(exc_info.value) == "Cannot determine wheel filename"
    with pytest.raises(PylockValidationError) as exc_info:
        _ = PackageSdist(url="https://e.com/dir/", hashes=HASHES).filename
    assert str(exc_info.value) == "Cannot determine sdist filename"
    with pytest.raises(PylockValidationError) as exc_info:
        _ = PackageWheel(name="", path="dir/", url="", hashes=HASHES).filename
    assert str(exc_info.value) == "Cannot determine wheel filename"


def test_is_direct() -> None:
    name = canonicalize_name("example")
    sdist = PackageSdist(path="example-1.0.tar.gz", hashes=HASHES)
    wheel = PackageWheel(path="example-1.0-py3-none-any.whl", hashes=HASHES)
    assert Package(name=name, sdist=sdist).is_direct is False
    assert Package(name=name, wheels=[wheel]).is_direct is False
    assert Package(name=name, sdist=sdist, wheels=[wheel]).is_direct is False
    assert Package(name=name, sdist=sdist, wheels=[]).is_direct is False
    assert Package(name=name, directory=PackageDirectory(path=".")).is_direct is True
    from_vcs = Package(name=name, vcs=PackageVcs(type="git", url="u", commit_id="c"))
    assert from_vcs.is_direct is True
    from_archive = Package(
        name=name, archive=PackageArchive(path="e.zip", hashes=HASHES)
    )
    assert from_archive.is_direct is True
    no_wheels = Package(name=name, directory=PackageDirectory(path="."), wheels=[])
    assert no_wheels.is_direct is True
    assert Package(name=name).is_direct is True
