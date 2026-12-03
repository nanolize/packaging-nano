"""Contract tests for ``packaging.utils.parse_wheel_filename``."""

from __future__ import annotations

import pytest

from packaging.tags import Tag
from packaging.utils import InvalidWheelFilename, parse_wheel_filename
from packaging.version import Version


def py3_any() -> frozenset[Tag]:
    return frozenset({Tag("py3", "none", "any")})


def test_simple_wheel() -> None:
    result = parse_wheel_filename("foo-1.0-py3-none-any.whl")
    assert result == ("foo", Version("1.0"), (), py3_any())
    assert isinstance(result, tuple)
    name, version, build, tags = result
    assert isinstance(name, str)
    assert isinstance(version, Version)
    assert str(version) == "1.0"
    assert isinstance(build, tuple)
    assert len(build) == 0
    assert isinstance(tags, frozenset)
    assert sorted(str(tag) for tag in tags) == ["py3-none-any"]


@pytest.mark.parametrize(
    ("filename", "name"),
    [
        ("a-1.0-py3-none-any.whl", "a"),
        ("some_PACKAGE-1.0-py3-none-any.whl", "some-package"),
        ("Foo.Bar_baz-1.0-py3-none-any.whl", "foo-bar-baz"),
        ("foo.bar-1.0-py3-none-any.whl", "foo-bar"),
        ("foo..bar-1.0-py3-none-any.whl", "foo-bar"),
        ("foo_b\u00e1r-1.0-py3-none-any.whl", "foo-b\u00e1r"),
        ("_foo-1.0-py3-none-any.whl", "-foo"),
        ("foo_-1.0-py3-none-any.whl", "foo-"),
        ("0-1.0-py3-none-any.whl", "0"),
    ],
)
def test_project_name_is_normalized(filename: str, name: str) -> None:
    assert parse_wheel_filename(filename) == (name, Version("1.0"), (), py3_any())


@pytest.mark.parametrize(
    ("filename", "version"),
    [
        ("foo-1.0.0-py3-none-any.whl", "1.0.0"),
        ("foo-2-py3-none-any.whl", "2"),
        ("foo-v1.0-py3-none-any.whl", "1.0"),
        ("foo-1.0+local-py3-none-any.whl", "1.0+local"),
        ("foo-1!2.0a1.post2.dev3-py3-none-any.whl", "1!2.0a1.post2.dev3"),
    ],
)
def test_version_is_parsed(filename: str, version: str) -> None:
    parsed = parse_wheel_filename(filename)
    assert parsed == ("foo", Version(version), (), py3_any())
    assert str(parsed[1]) == version


@pytest.mark.parametrize(
    ("filename", "number", "suffix"),
    [
        ("foo-1.0-0-py3-none-any.whl", 0, ""),
        ("foo-1.0-1000-py3-none-any.whl", 1000, ""),
        ("foo-1.0-1000abc-py3-none-any.whl", 1000, "abc"),
        ("foo-1.0-007x-py3-none-any.whl", 7, "x"),
        ("foo-1.0-1_2-py3-none-any.whl", 1, "_2"),
        ("foo-1.0-2b3-py3-none-any.whl", 2, "b3"),
    ],
)
def test_build_tag_is_number_and_suffix(
    filename: str, number: int, suffix: str
) -> None:
    parsed = parse_wheel_filename(filename)
    assert parsed == ("foo", Version("1.0"), (number, suffix), py3_any())
    parts: list[object] = list(parsed[2])
    assert len(parts) == 2
    assert isinstance(parts[0], int)
    assert isinstance(parts[1], str)


def test_no_build_tag_gives_empty_tuple() -> None:
    without = parse_wheel_filename("foo-1.0-py3-none-any.whl")
    with_build = parse_wheel_filename("foo-1.0-1-py3-none-any.whl")
    assert without[2] == ()
    assert with_build[2] == (1, "")
    assert without[:2] == with_build[:2]
    assert without[3] == with_build[3]


@pytest.mark.parametrize(
    ("filename", "tags"),
    [
        ("foo-1.0-cp310-cp310-linux_x86_64.whl", {("cp310", "cp310", "linux_x86_64")}),
        (
            "foo-1.0-py2.py3-none-any.whl",
            {("py2", "none", "any"), ("py3", "none", "any")},
        ),
        (
            "foo-1.0-cp310-cp310-manylinux2014_x86_64.manylinux_2_17_x86_64.whl",
            {
                ("cp310", "cp310", "manylinux2014_x86_64"),
                ("cp310", "cp310", "manylinux_2_17_x86_64"),
            },
        ),
        (
            "foo-1.0-py2.py3-abi3.none-a.b.whl",
            {
                ("py2", "abi3", "a"),
                ("py2", "abi3", "b"),
                ("py2", "none", "a"),
                ("py2", "none", "b"),
                ("py3", "abi3", "a"),
                ("py3", "abi3", "b"),
                ("py3", "none", "a"),
                ("py3", "none", "b"),
            },
        ),
        ("foo-1.0-py3.py3-none-any.whl", {("py3", "none", "any")}),
        ("foo-1.0-PY3-NONE-ANY.whl", {("py3", "none", "any")}),
    ],
)
def test_compressed_tag_sets_are_expanded(
    filename: str, tags: set[tuple[str, str, str]]
) -> None:
    for validate_order in (False, True):
        parsed = parse_wheel_filename(filename, validate_order=validate_order)
        assert parsed[:3] == ("foo", Version("1.0"), ())
        assert parsed[3] == frozenset(Tag(*parts) for parts in tags)
        assert {(tag.interpreter, tag.abi, tag.platform) for tag in parsed[3]} == tags


def test_build_tag_with_compressed_tags() -> None:
    assert parse_wheel_filename("Foo_Bar-2.1-3post-py2.py3-none-any.whl") == (
        "foo-bar",
        Version("2.1"),
        (3, "post"),
        frozenset({Tag("py2", "none", "any"), Tag("py3", "none", "any")}),
    )


@pytest.mark.parametrize(
    "filename",
    [
        "",
        "foo-1.0-py3-none-any",
        "foo-1.0-py3-none-any.wheel",
        "foo-1.0-py3-none-any.WHL",
        "foo-1.0-py3-none-any.whl ",
        "foo-1.0.tar.gz",
    ],
)
def test_wrong_extension_is_rejected(filename: str) -> None:
    with pytest.raises(InvalidWheelFilename) as excinfo:
        parse_wheel_filename(filename)
    assert str(excinfo.value) == (
        f"Invalid wheel filename (extension must be '.whl'): {filename!r}"
    )


@pytest.mark.parametrize(
    "stem",
    [
        "",
        "foo",
        "foo-1.0",
        "foo-1.0-py3",
        "foo-1.0-py3-none",
        "foo-1.0-1-2-py3-none-any",
        "foo-1.0-200-py3-none-any-junk",
    ],
)
def test_wrong_number_of_parts_is_rejected(stem: str) -> None:
    with pytest.raises(InvalidWheelFilename) as excinfo:
        parse_wheel_filename(stem + ".whl")
    assert str(excinfo.value) == (
        f"Invalid wheel filename (wrong number of parts): {stem!r}"
    )


@pytest.mark.parametrize(
    "stem",
    [
        "foo__bar-1.0-py3-none-any",
        "__foo-1.0-py3-none-any",
        "foo\n-1.0-py3-none-any",
        "foo#bar-1.0-py3-none-any",
        "foo bar-1.0-py3-none-any",
        "dir/foo-1.0-py3-none-any",
        "-1.0-py3-none-any",
        "-1.0-200-py3-none-any",
        "----",
    ],
)
def test_invalid_project_name_is_rejected(stem: str) -> None:
    with pytest.raises(InvalidWheelFilename) as excinfo:
        parse_wheel_filename(stem + ".whl")
    assert str(excinfo.value) == f"Invalid project name: {stem!r}"


@pytest.mark.parametrize(
    "stem",
    ["foobar-1.x-py3-none-any", "foo--py3-none-any", "foo-one-1-py3-none-any"],
)
def test_invalid_version_is_rejected(stem: str) -> None:
    with pytest.raises(InvalidWheelFilename) as excinfo:
        parse_wheel_filename(stem + ".whl")
    assert str(excinfo.value) == f"Invalid wheel filename (invalid version): {stem!r}"


@pytest.mark.parametrize(
    ("stem", "build"),
    [
        ("foo-1.0-abc-py3-none-any", "abc"),
        ("foo-1.0-x1-py3-none-any", "x1"),
        ("foo-1.0--py3-none-any", ""),
        ("foo-1.0-_1-py3-none-any", "_1"),
        ("foo-1.0-\u0663-py3-none-any", "\u0663"),
        ("foo-1.0-1\n-py3-none-any", "1\n"),
        ("foo-1.0-1\nabc-py3-none-any", "1\nabc"),
    ],
)
def test_invalid_build_number_is_rejected(stem: str, build: str) -> None:
    with pytest.raises(InvalidWheelFilename) as excinfo:
        parse_wheel_filename(stem + ".whl")
    assert str(excinfo.value) == f"Invalid build number: {build} in {stem!r}"


@pytest.mark.parametrize(
    "stem",
    [
        "foo-1.0--none-any",
        "foo-1.0-py3--any",
        "foo-1.0-py3-none-",
        "foo-1.0-py3.-none-any",
        "foo-1.0-py3-none-any.",
        "foo-1.0-3py-none-any",
        "foo-1.0-1-3py-none-any",
        "playlyfe-0.1.1-2_7-none-any",
    ],
)
def test_invalid_tag_component_is_rejected(stem: str) -> None:
    for validate_order in (False, True):
        with pytest.raises(InvalidWheelFilename) as excinfo:
            parse_wheel_filename(stem + ".whl", validate_order=validate_order)
        assert str(excinfo.value) == (
            f"Invalid wheel filename (invalid tag component): {stem!r}"
        )


@pytest.mark.parametrize(
    ("stem", "tags"),
    [
        ("foo-1.0-py3.py2-none-any", {"py2-none-any", "py3-none-any"}),
        ("foo-1.0-py3-none.abi3-any", {"py3-abi3-any", "py3-none-any"}),
        ("foo-1.0-cp39-cp39-b.a", {"cp39-cp39-a", "cp39-cp39-b"}),
        (
            "foo-1.0-7-cp310-cp310-manylinux_2_17_x86_64.manylinux2014_x86_64",
            {
                "cp310-cp310-manylinux2014_x86_64",
                "cp310-cp310-manylinux_2_17_x86_64",
            },
        ),
    ],
)
def test_unsorted_tags_are_rejected_only_with_validate_order(
    stem: str, tags: set[str]
) -> None:
    filename = stem + ".whl"
    assert {str(tag) for tag in parse_wheel_filename(filename)[3]} == tags
    assert {
        str(tag) for tag in parse_wheel_filename(filename, validate_order=False)[3]
    } == tags
    with pytest.raises(InvalidWheelFilename) as excinfo:
        parse_wheel_filename(filename, validate_order=True)
    assert str(excinfo.value) == (
        "Invalid wheel filename (compressed tag set components must be in "
        f"sorted order per PEP 425): {stem!r}"
    )
    # A refused call leaves the default behavior as it was.
    assert {str(tag) for tag in parse_wheel_filename(filename)[3]} == tags


def test_interpreter_that_is_not_an_identifier_is_rejected() -> None:
    with pytest.raises(InvalidWheelFilename) as excinfo:
        parse_wheel_filename("playlyfe-0.1.1-2.7.6-none-any.whl")
    assert str(excinfo.value) == (
        "Invalid wheel filename (invalid tag component): "
        "'playlyfe-0.1.1-2.7.6-none-any'"
    )


def test_sorted_tags_pass_with_validate_order() -> None:
    filename = "foo-2-py2.py3-none-manylinux2014_x86_64.manylinux_2_17_x86_64.whl"
    expected = (
        "foo",
        Version("2"),
        (),
        frozenset(
            {
                Tag("py2", "none", "manylinux2014_x86_64"),
                Tag("py2", "none", "manylinux_2_17_x86_64"),
                Tag("py3", "none", "manylinux2014_x86_64"),
                Tag("py3", "none", "manylinux_2_17_x86_64"),
            }
        ),
    )
    assert parse_wheel_filename(filename, validate_order=True) == expected
    assert parse_wheel_filename(filename) == expected


def test_name_is_checked_before_version_build_and_tags() -> None:
    with pytest.raises(InvalidWheelFilename, match="Invalid project name"):
        parse_wheel_filename("foo__bar-1.x-abc--none-any.whl")
    with pytest.raises(InvalidWheelFilename, match=r"\(invalid version\)"):
        parse_wheel_filename("foo-1.x-abc--none-any.whl")
    with pytest.raises(InvalidWheelFilename, match="Invalid build number: abc in"):
        parse_wheel_filename("foo-1.0-abc--none-any.whl")
    with pytest.raises(InvalidWheelFilename, match=r"\(invalid tag component\)"):
        parse_wheel_filename("foo-1.0-1--none-any.whl")


def test_invalid_wheel_filename_is_caught_as_value_error() -> None:
    with pytest.raises(ValueError, match="Invalid wheel filename") as excinfo:
        parse_wheel_filename("foo-1.0.whl")
    assert isinstance(excinfo.value, InvalidWheelFilename)
