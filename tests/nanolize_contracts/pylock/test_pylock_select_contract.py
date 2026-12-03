# ruff: noqa: INP001
"""Selecting packages and artifacts from a lock with Pylock.select."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest

from packaging.pylock import (
    PackageArchive,
    PackageDirectory,
    PackageSdist,
    PackageVcs,
    PackageWheel,
    Pylock,
    PylockSelectError,
)
from packaging.tags import Tag

if TYPE_CHECKING:
    from packaging.markers import Environment

HASHES = {"sha256": "abc123"}
TAGS = [
    Tag("cp312", "cp312", "manylinux_2_17_x86_64"),
    Tag("py3", "none", "any"),
]


def environment(python_full_version: str = "3.12.12") -> Environment:
    return {
        "implementation_name": "cpython",
        "implementation_version": python_full_version,
        "os_name": "posix",
        "platform_machine": "x86_64",
        "platform_release": "6.8.0",
        "platform_system": "Linux",
        "platform_version": "#1",
        "python_full_version": python_full_version,
        "platform_python_implementation": "CPython",
        "python_version": ".".join(python_full_version.split(".")[:2]),
        "sys_platform": "linux",
    }


def make_lock(*packages: dict[str, Any], **extra: object) -> Pylock:
    data: dict[str, Any] = {
        "lock-version": "1.0",
        "created-by": "tool",
        "packages": list(packages),
    }
    data.update(extra)
    return Pylock.from_dict(data)


def wheel(file_name: str) -> dict[str, Any]:
    return {"path": f"wheels/{file_name}", "hashes": HASHES}


def sdist(file_name: str) -> dict[str, Any]:
    return {"path": f"sdists/{file_name}", "hashes": HASHES}


def selected(lock: Pylock, **kwargs: Any) -> list[tuple[str, object]]:  # noqa: ANN401
    kwargs.setdefault("environment", environment())
    kwargs.setdefault("tags", TAGS)
    return [(package.name, dist) for package, dist in lock.select(**kwargs)]


def select_error(lock: Pylock, **kwargs: Any) -> str:  # noqa: ANN401
    with pytest.raises(PylockSelectError) as exc_info:
        selected(lock, **kwargs)
    return str(exc_info.value)


def test_empty_lock_selects_nothing() -> None:
    assert selected(make_lock()) == []


def test_each_kind_of_source_is_yielded_in_package_order() -> None:
    lock = make_lock(
        {"name": "from-vcs", "vcs": {"type": "git", "url": "u", "commit-id": "c"}},
        {"name": "from-directory", "directory": {"path": "./local"}},
        {"name": "from-archive", "archive": {"path": "a.zip", "hashes": HASHES}},
        {"name": "only-sdist", "sdist": sdist("only_sdist-1.0.tar.gz")},
        {"name": "with-wheel", "wheels": [wheel("with_wheel-1.0-py3-none-any.whl")]},
    )
    assert selected(lock) == [
        ("from-vcs", PackageVcs(type="git", url="u", commit_id="c")),
        ("from-directory", PackageDirectory(path="./local")),
        ("from-archive", PackageArchive(path="a.zip", hashes=HASHES)),
        (
            "only-sdist",
            PackageSdist(path="sdists/only_sdist-1.0.tar.gz", hashes=HASHES),
        ),
        (
            "with-wheel",
            PackageWheel(path="wheels/with_wheel-1.0-py3-none-any.whl", hashes=HASHES),
        ),
    ]
    pairs = list(lock.select(environment=environment(), tags=TAGS))
    assert [package for package, _ in pairs] == list(lock.packages)


def test_wheel_is_chosen_by_the_order_of_the_tags() -> None:
    lock = make_lock(
        {
            "name": "example",
            "sdist": sdist("example-1.0.tar.gz"),
            "wheels": [
                wheel("example-1.0-cp312-cp312-win_amd64.whl"),
                wheel("example-1.0-py3-none-any.whl"),
                wheel("example-1.0-cp312-cp312-manylinux_2_17_x86_64.whl"),
            ],
        }
    )
    specific = PackageWheel(
        path="wheels/example-1.0-cp312-cp312-manylinux_2_17_x86_64.whl", hashes=HASHES
    )
    generic = PackageWheel(path="wheels/example-1.0-py3-none-any.whl", hashes=HASHES)
    assert selected(lock) == [("example", specific)]
    assert selected(lock, tags=list(reversed(TAGS))) == [("example", generic)]
    assert selected(lock, tags=[Tag("py3", "none", "any")]) == [("example", generic)]


def test_sdist_is_the_fallback_when_no_wheel_fits() -> None:
    lock = make_lock(
        {
            "name": "example",
            "sdist": sdist("example-1.0.tar.gz"),
            "wheels": [wheel("example-1.0-cp312-cp312-win_amd64.whl")],
        }
    )
    fallback = PackageSdist(path="sdists/example-1.0.tar.gz", hashes=HASHES)
    assert selected(lock) == [("example", fallback)]
    assert selected(lock, tags=[]) == [("example", fallback)]


def test_no_fitting_wheel_and_no_sdist_is_an_error() -> None:
    lock = make_lock(
        {"name": "fine", "directory": {"path": "."}},
        {
            "name": "example",
            "wheels": [wheel("example-1.0-cp312-cp312-win_amd64.whl")],
        },
    )
    assert select_error(lock) == (
        "No wheel found matching the provided tags for package 'example' "
        "at packages[1], and no sdist available as a fallback"
    )
    assert select_error(lock, tags=[]) == (
        "No wheel found matching the provided tags for package 'example' "
        "at packages[1], and no sdist available as a fallback"
    )


def test_prefer_sdist_predicate_is_asked_for_packages_with_an_sdist() -> None:
    lock = make_lock(
        {
            "name": "both",
            "sdist": sdist("both-1.0.tar.gz"),
            "wheels": [wheel("both-1.0-py3-none-any.whl")],
        },
        {
            "name": "other",
            "sdist": sdist("other-1.0.tar.gz"),
            "wheels": [wheel("other-1.0-py3-none-any.whl")],
        },
        {"name": "wheel-only", "wheels": [wheel("wheel_only-1.0-py3-none-any.whl")]},
        {"name": "local", "directory": {"path": "."}},
    )
    asked: list[str] = []

    def prefer_both(name: str) -> bool:
        asked.append(name)
        return name == "both"

    assert selected(lock, prefer_sdist_predicate=prefer_both) == [
        ("both", PackageSdist(path="sdists/both-1.0.tar.gz", hashes=HASHES)),
        (
            "other",
            PackageWheel(path="wheels/other-1.0-py3-none-any.whl", hashes=HASHES),
        ),
        (
            "wheel-only",
            PackageWheel(path="wheels/wheel_only-1.0-py3-none-any.whl", hashes=HASHES),
        ),
        ("local", PackageDirectory(path=".")),
    ]
    assert asked == ["both", "other"]
    assert selected(lock, prefer_sdist_predicate=lambda _: False) == selected(lock)
    assert selected(lock)[0] == (
        "both",
        PackageWheel(path="wheels/both-1.0-py3-none-any.whl", hashes=HASHES),
    )


def test_package_markers_decide_which_packages_are_selected() -> None:
    lock = make_lock(
        {
            "name": "on-linux",
            "marker": 'sys_platform == "linux"',
            "directory": {"path": "linux"},
        },
        {
            "name": "on-windows",
            "marker": 'sys_platform == "win32"',
            "directory": {"path": "windows"},
        },
        {
            "name": "old-python",
            "marker": 'python_version < "3.12"',
            "requires-python": "<3.12",
            "directory": {"path": "old"},
        },
        {"name": "always", "directory": {"path": "always"}},
    )
    assert [name for name, _ in selected(lock)] == ["on-linux", "always"]
    windows = dict(environment(), sys_platform="win32")
    assert [name for name, _ in selected(lock, environment=windows)] == [
        "on-windows",
        "always",
    ]
    assert [name for name, _ in selected(lock, environment=environment("3.11.4"))] == [
        "on-linux",
        "old-python",
        "always",
    ]


def test_extras_and_dependency_groups_are_given_to_package_markers() -> None:
    lock = make_lock(
        {"name": "base", "directory": {"path": "."}},
        {
            "name": "for-extra",
            "marker": '"feature-x" in extras',
            "directory": {"path": "."},
        },
        {
            "name": "for-dev",
            "marker": '"dev" in dependency_groups',
            "directory": {"path": "."},
        },
        {
            "name": "for-docs",
            "marker": '"docs" in dependency_groups',
            "directory": {"path": "."},
        },
        **{
            "extras": ["feature-x"],
            "dependency-groups": ["dev", "docs"],
            "default-groups": ["dev"],
        },
    )

    def names(**kwargs: Any) -> list[str]:  # noqa: ANN401
        return [name for name, _ in selected(lock, **kwargs)]

    assert names() == ["base", "for-dev"]
    assert names(extras=[]) == ["base", "for-dev"]
    assert names(extras=["feature-x"]) == ["base", "for-extra", "for-dev"]
    assert names(extras=["Feature_X"]) == ["base", "for-extra", "for-dev"]
    assert names(dependency_groups=[]) == ["base"]
    assert names(dependency_groups=["docs"]) == ["base", "for-docs"]
    assert names(dependency_groups=["Docs", "dev"]) == ["base", "for-dev", "for-docs"]
    assert names(extras={"feature-x"}, dependency_groups=frozenset()) == [
        "base",
        "for-extra",
    ]


def test_undeclared_extras_and_groups_are_refused() -> None:
    lock = make_lock(
        {"name": "base", "directory": {"path": "."}},
        **{
            "extras": ["known"],
            "dependency-groups": ["dev"],
            "default-groups": ["default"],
        },
    )
    assert select_error(lock, extras=["Zeta", "known", "alpha_one"]) == (
        "Undeclared extras: alpha-one, zeta"
    )
    assert select_error(lock, dependency_groups=["test", "dev", "Lint"]) == (
        "Undeclared dependency groups: lint, test"
    )
    assert select_error(lock, extras=["nope"], dependency_groups=["nope"]) == (
        "Undeclared extras: nope"
    )
    assert selected(lock, extras=["known"], dependency_groups=["dev", "default"]) == [
        ("base", PackageDirectory(path="."))
    ]
    assert select_error(make_lock(), extras=["known"]) == "Undeclared extras: known"


def test_lock_requires_python_is_checked_against_the_environment() -> None:
    lock = make_lock(
        {"name": "base", "directory": {"path": "."}},
        **{"requires-python": ">=3.12.5,<3.13"},
    )
    assert [name for name, _ in selected(lock)] == ["base"]
    assert [name for name, _ in selected(lock, environment=environment("3.12.5"))] == [
        "base"
    ]
    assert select_error(lock, environment=environment("3.12.4")) == (
        "python_full_version '3.12.4' in provided environment does not satisfy "
        "the Python version requirement '<3.13,>=3.12.5'"
    )
    assert select_error(lock, environment=environment("3.13.0")) == (
        "python_full_version '3.13.0' in provided environment does not satisfy "
        "the Python version requirement '<3.13,>=3.12.5'"
    )


def test_package_requires_python_is_checked_for_selected_packages() -> None:
    lock = make_lock(
        {"name": "base", "directory": {"path": "."}},
        {"name": "newer", "requires-python": ">=3.13", "directory": {"path": "."}},
    )
    assert select_error(lock) == (
        "python_full_version '3.12.12' in provided environment does not satisfy "
        "the Python version requirement '>=3.13' for package 'newer' at packages[1]"
    )
    assert [name for name, _ in selected(lock, environment=environment("3.13.1"))] == [
        "base",
        "newer",
    ]


def test_environments_of_the_lock_must_hold_one_that_fits() -> None:
    package = {"name": "base", "directory": {"path": "."}}
    message = (
        "Provided environment does not satisfy any of the environments "
        "specified in the lock file"
    )
    fitting = make_lock(
        package,
        environments=['sys_platform == "win32"', 'sys_platform == "linux"'],
    )
    assert [name for name, _ in selected(fitting)] == ["base"]
    other = make_lock(package, environments=['sys_platform == "win32"'])
    assert select_error(other) == message
    assert select_error(make_lock(package, environments=[])) == message
    windows = dict(environment(), sys_platform="win32")
    assert [name for name, _ in selected(other, environment=windows)] == ["base"]


def test_two_selected_packages_of_one_name_are_an_error() -> None:
    lock = make_lock(
        {"name": "other", "directory": {"path": "."}},
        {
            "name": "example",
            "marker": 'sys_platform == "linux"',
            "directory": {"path": "one"},
        },
        {
            "name": "example",
            "marker": 'os_name == "posix"',
            "directory": {"path": "two"},
        },
    )
    assert select_error(lock) == (
        "Multiple packages with the name 'example' are selected "
        "at packages[2] and packages[1]"
    )
    windows = dict(environment(), sys_platform="win32")
    assert selected(lock, environment=windows) == [
        ("other", PackageDirectory(path=".")),
        ("example", PackageDirectory(path="two")),
    ]


def test_select_can_be_repeated_and_uses_defaults_for_direct_packages() -> None:
    lock = make_lock({"name": "base", "directory": {"path": "."}})
    expected = [("base", PackageDirectory(path="."))]
    assert selected(lock) == expected
    assert selected(lock) == expected
    assert [(package.name, dist) for package, dist in lock.select()] == expected
