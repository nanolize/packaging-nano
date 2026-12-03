"""The tag and platform generators of packaging.tags, with every input given."""

from __future__ import annotations

import collections.abc
import sys
import sysconfig

import pytest

from packaging import tags
from packaging.tags import Tag


def names(found: collections.abc.Iterable[Tag]) -> list[str]:
    return [str(tag) for tag in found]


def test_interpreter_short_names() -> None:
    assert tags.INTERPRETER_SHORT_NAMES == {
        "python": "py",
        "cpython": "cp",
        "pypy": "pp",
        "ironpython": "ip",
        "jython": "jy",
    }


class TestMacPlatforms:
    def test_oldest_intel_release(self) -> None:
        result = tags.mac_platforms((10, 4), "x86_64")
        assert isinstance(result, collections.abc.Iterator)
        assert list(result) == [
            "macosx_10_4_x86_64",
            "macosx_10_4_intel",
            "macosx_10_4_fat64",
            "macosx_10_4_fat3",
            "macosx_10_4_universal2",
            "macosx_10_4_universal",
        ]

    def test_release_before_intel_has_no_x86_64_platform(self) -> None:
        assert list(tags.mac_platforms((10, 3), "x86_64")) == []

    def test_i386_goes_down_to_10_4(self) -> None:
        assert list(tags.mac_platforms((10, 5), "i386")) == [
            "macosx_10_5_i386",
            "macosx_10_5_intel",
            "macosx_10_5_fat3",
            "macosx_10_5_fat",
            "macosx_10_5_universal",
            "macosx_10_4_i386",
            "macosx_10_4_intel",
            "macosx_10_4_fat3",
            "macosx_10_4_fat",
            "macosx_10_4_universal",
        ]

    def test_ppc64_only_on_10_4_and_10_5(self) -> None:
        assert list(tags.mac_platforms((10, 6), "ppc64")) == [
            "macosx_10_5_ppc64",
            "macosx_10_5_fat64",
            "macosx_10_5_universal",
            "macosx_10_4_ppc64",
            "macosx_10_4_fat64",
            "macosx_10_4_universal",
        ]

    def test_ppc_ends_with_10_6(self) -> None:
        result = list(tags.mac_platforms((10, 7), "ppc"))
        assert len(result) == 28
        assert result[:4] == [
            "macosx_10_6_ppc",
            "macosx_10_6_fat3",
            "macosx_10_6_fat",
            "macosx_10_6_universal",
        ]
        assert result[-4:] == [
            "macosx_10_0_ppc",
            "macosx_10_0_fat3",
            "macosx_10_0_fat",
            "macosx_10_0_universal",
        ]

    def test_unknown_architecture_has_its_own_format_only(self) -> None:
        assert list(tags.mac_platforms((10, 1), "sparc")) == [
            "macosx_10_1_sparc",
            "macosx_10_0_sparc",
        ]

    def test_arm64_on_macos_11(self) -> None:
        assert list(tags.mac_platforms((11, 0), "arm64")) == [
            "macosx_11_0_arm64",
            "macosx_11_0_universal2",
            *[f"macosx_10_{minor}_universal2" for minor in range(16, 3, -1)],
        ]

    def test_minor_version_of_macos_11_and_later_is_not_used(self) -> None:
        assert list(tags.mac_platforms((12, 3), "arm64")) == list(
            tags.mac_platforms((12, 0), "arm64")
        )
        assert list(tags.mac_platforms((12, 3), "arm64"))[:4] == [
            "macosx_12_0_arm64",
            "macosx_12_0_universal2",
            "macosx_11_0_arm64",
            "macosx_11_0_universal2",
        ]

    def test_x86_64_on_macos_12_reaches_back_to_10_4(self) -> None:
        formats = ["x86_64", "intel", "fat64", "fat3", "universal2", "universal"]
        versions = ["12_0", "11_0", *[f"10_{minor}" for minor in range(16, 3, -1)]]
        assert list(tags.mac_platforms((12, 3), "x86_64")) == [
            f"macosx_{version}_{binary_format}"
            for version in versions
            for binary_format in formats
        ]


class TestIOSPlatforms:
    def test_first_supported_release(self) -> None:
        result = tags.ios_platforms((12, 0), "arm64_iphoneos")
        assert isinstance(result, collections.abc.Iterator)
        assert list(result) == ["ios_12_0_arm64_iphoneos"]

    def test_before_first_supported_release(self) -> None:
        assert list(tags.ios_platforms((11, 9), "arm64_iphoneos")) == []

    def test_minors_then_older_majors(self) -> None:
        assert list(tags.ios_platforms((13, 1), "arm64-iphonesimulator")) == [
            "ios_13_1_arm64_iphonesimulator",
            "ios_13_0_arm64_iphonesimulator",
            *[f"ios_12_{minor}_arm64_iphonesimulator" for minor in range(9, -1, -1)],
        ]


class TestAndroidPlatforms:
    def test_levels_down_to_16(self) -> None:
        result = tags.android_platforms(18, "arm64_v8a")
        assert isinstance(result, collections.abc.Iterator)
        assert list(result) == [
            "android_18_arm64_v8a",
            "android_17_arm64_v8a",
            "android_16_arm64_v8a",
        ]

    def test_lowest_level_and_below(self) -> None:
        assert list(tags.android_platforms(16, "x86_64")) == ["android_16_x86_64"]
        assert list(tags.android_platforms(15, "x86_64")) == []

    def test_abi_is_normalized(self) -> None:
        assert list(tags.android_platforms(16, "arm64-v8a")) == ["android_16_arm64_v8a"]
        assert list(tags.android_platforms(api_level=16, abi="armeabi.v7a x")) == [
            "android_16_armeabi_v7a_x"
        ]


class TestCPythonTags:
    def test_order_of_all_tags(self) -> None:
        result = tags.cpython_tags((3, 4), ["cp34d", "cp34"], ["p1", "p2"])
        assert isinstance(result, collections.abc.Iterator)
        assert names(result) == [
            "cp34-cp34d-p1",
            "cp34-cp34d-p2",
            "cp34-cp34-p1",
            "cp34-cp34-p2",
            "cp34-abi3-p1",
            "cp34-abi3-p2",
            "cp34-none-p1",
            "cp34-none-p2",
            "cp33-abi3-p1",
            "cp33-abi3-p2",
            "cp32-abi3-p1",
            "cp32-abi3-p2",
        ]

    def test_free_threaded_abi_uses_abi3t(self) -> None:
        assert names(tags.cpython_tags((3, 4), ["cp34t"], ["p1"])) == [
            "cp34-cp34t-p1",
            "cp34-abi3t-p1",
            "cp34-none-p1",
            "cp33-abi3t-p1",
            "cp32-abi3t-p1",
        ]

    def test_free_threading_is_read_from_the_first_abi(self) -> None:
        assert names(tags.cpython_tags((3, 3), ["cp33", "cp33t"], ["p1"])) == [
            "cp33-cp33-p1",
            "cp33-cp33t-p1",
            "cp33-abi3-p1",
            "cp33-none-p1",
            "cp32-abi3-p1",
        ]

    def test_given_stable_and_none_abis_are_not_repeated(self) -> None:
        expected = ["cp33-cp33-p1", "cp33-abi3-p1", "cp33-none-p1", "cp32-abi3-p1"]
        assert names(tags.cpython_tags((3, 3), ["cp33"], ["p1"])) == expected
        assert (
            names(tags.cpython_tags((3, 3), ["none", "cp33", "abi3"], ["p1"]))
            == expected
        )

    def test_two_digit_minor_version(self) -> None:
        result = names(tags.cpython_tags((3, 11), ["cp311"], ["p1"]))
        assert result[:4] == [
            "cp311-cp311-p1",
            "cp311-abi3-p1",
            "cp311-none-p1",
            "cp310-abi3-p1",
        ]
        assert result[-1] == "cp32-abi3-p1"
        assert len(result) == 12

    def test_version_longer_than_two_items(self) -> None:
        assert names(tags.cpython_tags((3, 3, 7), ["cp33"], ["p1"])) == [
            "cp33-cp33-p1",
            "cp33-abi3-p1",
            "cp33-none-p1",
            "cp32-abi3-p1",
        ]

    def test_first_and_last_version_around_abi3(self) -> None:
        assert names(tags.cpython_tags((3, 2), ["cp32"], ["p1"])) == [
            "cp32-cp32-p1",
            "cp32-abi3-p1",
            "cp32-none-p1",
        ]
        assert names(tags.cpython_tags((3, 1), ["cp31"], ["p1"])) == [
            "cp31-cp31-p1",
            "cp31-none-p1",
        ]
        assert names(tags.cpython_tags((2, 7), ["cp27mu"], ["p1"])) == [
            "cp27-cp27mu-p1",
            "cp27-none-p1",
        ]

    def test_major_only_version(self) -> None:
        assert names(tags.cpython_tags((3,), ["abi"], ["p1"])) == [
            "cp3-abi-p1",
            "cp3-none-p1",
        ]
        assert names(tags.cpython_tags((3,), platforms=["p1"])) == ["cp3-none-p1"]

    def test_no_platforms_and_no_abis(self) -> None:
        assert list(tags.cpython_tags((3, 4), ["cp34"], [])) == []
        assert names(tags.cpython_tags((3, 3), [], iter(["p1"]))) == [
            "cp33-abi3-p1",
            "cp33-none-p1",
            "cp32-abi3-p1",
        ]


class TestGenericTags:
    def test_order_of_all_tags(self) -> None:
        result = tags.generic_tags("sillywalk33", ["abi1", "abi2"], ["p1", "p2"])
        assert isinstance(result, collections.abc.Iterator)
        assert names(result) == [
            "sillywalk33-abi1-p1",
            "sillywalk33-abi1-p2",
            "sillywalk33-abi2-p1",
            "sillywalk33-abi2-p2",
            "sillywalk33-none-p1",
            "sillywalk33-none-p2",
        ]

    def test_none_abi_stays_where_it_is_given(self) -> None:
        assert names(tags.generic_tags("sw", ["none", "abi"], ["p1"])) == [
            "sw-none-p1",
            "sw-abi-p1",
        ]

    def test_no_abis_and_no_platforms(self) -> None:
        assert names(tags.generic_tags("sw", iter([]), iter(["p1"]))) == ["sw-none-p1"]
        assert list(tags.generic_tags("sw", ["abi"], [])) == []


class TestPurePythonTags:
    def test_version_then_major_then_older_minors(self) -> None:
        result = tags.pure_python_tags((3, 2))
        assert isinstance(result, collections.abc.Iterator)
        assert names(result) == [
            "py32-none-any",
            "py3-none-any",
            "py31-none-any",
            "py30-none-any",
        ]

    def test_minor_zero_and_major_only(self) -> None:
        assert names(tags.pure_python_tags((3, 0))) == ["py30-none-any", "py3-none-any"]
        assert names(tags.pure_python_tags([3])) == ["py3-none-any"]

    def test_two_digit_minor(self) -> None:
        result = names(tags.pure_python_tags((3, 11, 4)))
        assert result[:4] == [
            "py311-none-any",
            "py3-none-any",
            "py310-none-any",
            "py39-none-any",
        ]
        assert result[-1] == "py30-none-any"
        assert len(result) == 13

    def test_empty_version_is_refused(self) -> None:
        with pytest.raises(ValueError, match="at least one item") as excinfo:
            list(tags.pure_python_tags(()))
        assert str(excinfo.value) == "python_version must contain at least one item"

    def test_default_is_the_running_version(self) -> None:
        assert list(tags.pure_python_tags()) == list(
            tags.pure_python_tags(sys.version_info[:2])
        )
        first = next(tags.pure_python_tags())
        assert str(first) == f"py{sys.version_info[0]}{sys.version_info[1]}-none-any"


class TestCompatibleTags:
    def test_order_of_all_tags(self) -> None:
        result = tags.compatible_tags((3, 1), "cp31", ["p1", "p2"])
        assert isinstance(result, collections.abc.Iterator)
        assert names(result) == [
            "py31-none-p1",
            "py31-none-p2",
            "py3-none-p1",
            "py3-none-p2",
            "py30-none-p1",
            "py30-none-p2",
            "cp31-none-any",
            "py31-none-any",
            "py3-none-any",
            "py30-none-any",
        ]

    def test_without_interpreter(self) -> None:
        assert names(tags.compatible_tags((3, 0), platforms=["p1"])) == [
            "py30-none-p1",
            "py3-none-p1",
            "py30-none-any",
            "py3-none-any",
        ]

    def test_major_only_and_no_platforms(self) -> None:
        assert names(tags.compatible_tags((3,), "cp3", [])) == [
            "cp3-none-any",
            "py3-none-any",
        ]

    def test_ends_with_the_pure_python_tags(self) -> None:
        result = list(tags.compatible_tags((3, 7), "pp37", ["p1"]))
        pure = list(tags.pure_python_tags((3, 7)))
        assert len(pure) == 9
        assert result[-9:] == pure
        assert result[-10] == Tag("pp37", "none", "any")
        assert len(result) == 19


class TestRunningInterpreter:
    def test_name_and_version(self) -> None:
        name = sys.implementation.name
        assert tags.interpreter_name() == tags.INTERPRETER_SHORT_NAMES.get(name, name)
        nodot = sysconfig.get_config_var("py_version_nodot")
        expected = str(nodot) if nodot else "".join(map(str, sys.version_info[:2]))
        assert tags.interpreter_version() == expected
        assert tags.interpreter_version(warn=True) == expected

    def test_sys_tags_are_built_from_the_other_generators(self) -> None:
        result = list(tags.sys_tags())
        platforms = list(tags.platform_tags())
        pure = list(tags.pure_python_tags())
        assert platforms
        assert result[-len(pure) :] == pure
        assert {tag.platform for tag in result} == {*platforms, "any"}
        assert result[0].platform == platforms[0]
        assert result[0].abi == tags.interpreter_abi()
        assert result[0].interpreter == (
            tags.interpreter_name() + tags.interpreter_version()
        )
        assert len(set(result)) == len(result)
        assert result == list(tags.sys_tags(warn=True))

    def test_defaults_are_the_running_platforms(self) -> None:
        platforms = list(tags.platform_tags())
        assert names(tags.generic_tags("sw", ["abi"])) == [
            f"sw-{abi}-{platform_}" for abi in ("abi", "none") for platform_ in platforms
        ]
        assert names(tags.cpython_tags((3, 1), ["cp31"])) == [
            f"cp31-{abi}-{platform_}"
            for abi in ("cp31", "none")
            for platform_ in platforms
        ]
        assert names(tags.compatible_tags((3,))) == [
            *[f"py3-none-{platform_}" for platform_ in platforms],
            "py3-none-any",
        ]
