"""Inputs of packaging.tags whose results the tests leave open."""

from __future__ import annotations

from packaging import tags
from packaging.tags import Tag


def scenario_parse_tag_too_few_components_over_limit() -> list[str]:
    return sorted(str(tag) for tag in tags.parse_tag("a.b-c", limit=1))


def scenario_parse_tag_empty_component_with_limit_zero() -> list[str]:
    return sorted(str(tag) for tag in tags.parse_tag("py3--any", limit=0))


def scenario_parse_tag_unsorted_and_over_limit() -> list[str]:
    found = tags.parse_tag("py3.py2-none-any", validate_order=True, limit=1)
    return sorted(str(tag) for tag in found)


def scenario_parse_tag_unsorted_and_invalid_interpreter() -> list[str]:
    found = tags.parse_tag("py3.2py-none-any", validate_order=True)
    return sorted(str(tag) for tag in found)


def scenario_parse_tag_negative_limit_and_empty_tag() -> list[str]:
    return sorted(str(tag) for tag in tags.parse_tag("", limit=-5))


def scenario_parse_tag_unicode_identifier_interpreter() -> list[str]:
    return sorted(str(tag) for tag in tags.parse_tag("pý3-none-any"))


def scenario_parse_tag_abi_and_platform_with_symbols() -> list[str]:
    return sorted(str(tag) for tag in tags.parse_tag("py3-a+b-win 32"))


def scenario_parse_tag_mixed_case_compressed() -> list[str]:
    return sorted(str(tag) for tag in tags.parse_tag("Py2.PY3-None-ANY.any"))


def scenario_parse_tag_mixed_case_validate_order() -> list[str]:
    found = tags.parse_tag("PY3.py2-none-any", validate_order=True)
    return sorted(str(tag) for tag in found)


def scenario_parse_tag_four_components_over_limit() -> list[str]:
    return sorted(str(tag) for tag in tags.parse_tag("a.b-c-d-e", limit=1))


def scenario_tag_setstate_old_format_with_extra_keys() -> list[object]:
    tag = Tag("py3", "none", "any")
    tag.__setstate__(
        (
            {"ignored": 1},
            {"_interpreter": "Cp39", "_abi": "ABI3", "_platform": "Any", "more": 2},
        )
    )
    return [str(tag), tag.__getstate__(), tag == Tag("cp39", "abi3", "any")]


def scenario_tag_setstate_list_state() -> str:
    tag = Tag("py3", "none", "any")
    tag.__setstate__(["cp39", "cp39", "linux"])
    return str(tag)


def scenario_tag_setstate_empty_dict_state() -> str:
    tag = Tag("py3", "none", "any")
    tag.__setstate__((None, {}))
    return str(tag)


def scenario_tag_with_empty_components() -> list[object]:
    tag = Tag("", "", "")
    return [str(tag), tag.__getstate__(), tag == Tag("", "", "")]


def scenario_mac_platforms_10_16_x86_64_head() -> list[str]:
    return list(tags.mac_platforms((10, 16), "x86_64"))[:8]


def scenario_mac_platforms_before_10_0() -> list[str]:
    return list(tags.mac_platforms((9, 9), "x86_64"))


def scenario_mac_platforms_13_universal2_arch() -> list[str]:
    return list(tags.mac_platforms((13, 1), "universal2"))


def scenario_mac_platforms_11_i386() -> list[str]:
    return list(tags.mac_platforms((11, 0), "i386"))


def scenario_mac_platforms_10_5_intel_arch() -> list[str]:
    return list(tags.mac_platforms((10, 5), "intel"))


def scenario_mac_platforms_10_3_ppc64() -> list[str]:
    return list(tags.mac_platforms((10, 3), "ppc64"))


def scenario_ios_platforms_14_2_with_hyphens() -> list[str]:
    return list(tags.ios_platforms((14, 2), "x86_64-iphonesimulator"))


def scenario_ios_platforms_minor_above_nine() -> list[str]:
    return list(tags.ios_platforms((12, 11), "arm64_iphoneos"))


def scenario_android_platforms_level_zero() -> list[str]:
    return list(tags.android_platforms(0, "x86"))


def scenario_android_platforms_abi_with_space_and_dot() -> list[str]:
    return list(tags.android_platforms(17, "arm64-v8a.x y"))


def scenario_cpython_tags_upper_case_abi_and_platform() -> list[str]:
    return [str(tag) for tag in tags.cpython_tags((3, 3), ["CP33M"], ["Plat"])]


def scenario_cpython_tags_abi3_given_for_free_threaded_build() -> list[str]:
    found = tags.cpython_tags((3, 3), ["cp33t", "abi3", "abi3t", "none"], ["p"])
    return [str(tag) for tag in found]


def scenario_cpython_tags_non_cpython_first_abi() -> list[str]:
    return [str(tag) for tag in tags.cpython_tags((3, 3), ["weird", "cp33t"], ["p"])]


def scenario_cpython_tags_version_3_0() -> list[str]:
    return [str(tag) for tag in tags.cpython_tags((3, 0), ["cp30"], ["p"])]


def scenario_cpython_tags_version_4_1() -> list[str]:
    return [str(tag) for tag in tags.cpython_tags((4, 1), ["cp41"], ["p"])]


def scenario_cpython_tags_major_only_with_stable_abis() -> list[str]:
    return [str(tag) for tag in tags.cpython_tags((3,), ["abi3", "x", "none"], ["p"])]


def scenario_generic_tags_none_abi_repeated() -> list[str]:
    return [str(tag) for tag in tags.generic_tags("sw", ["none", "a", "none"], ["p"])]


def scenario_generic_tags_platform_repeated() -> list[str]:
    return [str(tag) for tag in tags.generic_tags("sw", ["a"], ["p", "p"])]


def scenario_pure_python_tags_three_item_version() -> list[str]:
    return [str(tag) for tag in tags.pure_python_tags((2, 1, 9))]


def scenario_pure_python_tags_empty_list() -> list[str]:
    return [str(tag) for tag in tags.pure_python_tags([])]


def scenario_compatible_tags_interpreter_py3() -> list[str]:
    return [str(tag) for tag in tags.compatible_tags((3, 1), "py3", ["p"])]


def scenario_compatible_tags_platform_any() -> list[str]:
    return [str(tag) for tag in tags.compatible_tags((3, 0), "cp30", ["any"])]


def scenario_compatible_tags_empty_interpreter_string() -> list[str]:
    return [str(tag) for tag in tags.compatible_tags((2, 0), "", ["p"])]


def scenario_selector_thing_tags_as_frozenset_and_keys_view() -> list[str]:
    selector = tags.create_compatible_tags_selector(
        [Tag("py3", "none", "b"), Tag("py3", "none", "a")]
    )
    things = [
        ("frozen", frozenset({Tag("py3", "none", "a")})),
        ("keys", {Tag("PY3", "NONE", "B"): 1}.keys()),
    ]
    return list(selector(things))


def scenario_selector_same_thing_listed_twice() -> list[str]:
    selector = tags.create_compatible_tags_selector(
        [Tag("py3", "none", "a"), Tag("py3", "none", "b")]
    )
    things = [
        ("x", {Tag("py3", "none", "b")}),
        ("y", {Tag("py3", "none", "b")}),
        ("x", {Tag("py3", "none", "a")}),
    ]
    return list(selector(things))


def scenario_selector_supported_tags_changed_after_creation() -> list[str]:
    supported = [Tag("py3", "none", "a")]
    selector = tags.create_compatible_tags_selector(supported)
    supported.append(Tag("py3", "none", "b"))
    things = [("a", {Tag("py3", "none", "a")}), ("b", {Tag("py3", "none", "b")})]
    return list(selector(things))
