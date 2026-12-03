"""Scenarios for wheel and sdist file name parsing in ``packaging.utils``."""

from __future__ import annotations

from packaging.utils import parse_sdist_filename, parse_wheel_filename


def wheel(filename: str, *, validate_order: bool = False) -> list[object]:
    name, version, build, tags = parse_wheel_filename(
        filename, validate_order=validate_order
    )
    return [str(name), str(version), list(build), sorted(str(tag) for tag in tags)]


def sdist(filename: str) -> list[str]:
    name, version = parse_sdist_filename(filename)
    return [str(name), str(version)]


def scenario_wheel_pure_python() -> list[object]:
    return wheel("requests-2.31.0-py3-none-any.whl")


def scenario_wheel_platform_specific_with_build() -> list[object]:
    return wheel("numpy-1.26.4-2-cp312-cp312-win_amd64.whl")


def scenario_wheel_name_with_dots_and_upper_case() -> list[object]:
    return wheel("Zope.Interface-6.0-py3-none-any.whl")


def scenario_wheel_name_single_underscores_at_both_ends() -> list[object]:
    return wheel("_x_-1-py3-none-any.whl")


def scenario_wheel_name_of_digits() -> list[object]:
    return wheel("2048-1-py3-none-any.whl")


def scenario_wheel_name_with_non_ascii_letter_and_build() -> list[object]:
    return wheel("caf\u00c9_x-1.0-5-py3-none-any.whl")


def scenario_wheel_version_with_epoch_and_local() -> list[object]:
    return wheel("pkg-2!1.0.0rc1+Cpu.7-py3-none-any.whl")


def scenario_wheel_version_alternate_spelling() -> list[object]:
    return wheel("pkg-1.0.0.ALPHA2-py3-none-any.whl")


def scenario_wheel_build_number_with_leading_zeros() -> list[object]:
    return wheel("pkg-1.0-000-py3-none-any.whl")


def scenario_wheel_build_suffix_with_dots_and_plus() -> list[object]:
    return wheel("pkg-1.0-12.3+x_Y-py3-none-any.whl")


def scenario_wheel_build_number_huge() -> list[object]:
    return wheel("pkg-1.0-123456789012345678901234567890-py3-none-any.whl")


def scenario_wheel_three_way_compressed_tags() -> list[object]:
    return wheel("pkg-1.0-cp38.cp39-abi3.cp38-linux_x86_64.macosx_10_9_x86_64.whl")


def scenario_wheel_three_way_compressed_tags_validated() -> list[object]:
    return wheel(
        "pkg-1.0-cp38.cp39-abi3.cp38-linux_x86_64.macosx_10_9_x86_64.whl",
        validate_order=True,
    )


def scenario_wheel_repeated_tag_members() -> list[object]:
    return wheel("pkg-1.0-py3.py3.py2-none.none-any.any.whl")


def scenario_wheel_upper_case_tags() -> list[object]:
    return wheel("pkg-1.0-CP311-CP311-Win_AMD64.whl")


def scenario_wheel_double_whl_suffix() -> list[object]:
    return wheel("pkg-1.0-py3-none-any.whl.whl")


def scenario_wheel_double_whl_suffix_validated() -> list[object]:
    return wheel("pkg-1.0-py3-none-whl.any.whl", validate_order=True)


def scenario_wheel_equal_members_validated() -> list[object]:
    return wheel("pkg-1.0-py3.py3-none-any.whl", validate_order=True)


def scenario_wheel_unsorted_interpreters_validated() -> list[object]:
    return wheel("pkg-1.0-py3.py2-none-any.whl", validate_order=True)


def scenario_wheel_unsorted_platforms_with_build_validated() -> list[object]:
    return wheel("pkg-1.0-4-py3-none-win32.any.whl", validate_order=True)


def scenario_wheel_interpreter_with_hash_sign() -> list[object]:
    return wheel("pkg-1.0-py#3-none-any.whl")


def scenario_wheel_abi_and_platform_not_identifiers() -> list[object]:
    return wheel("pkg-1.0-py3-3#abi-9+plat.whl")


def scenario_wheel_only_extension() -> list[object]:
    return wheel(".whl")


def scenario_wheel_extension_in_upper_case() -> list[object]:
    return wheel("pkg-1.0-py3-none-any.Whl")


def scenario_wheel_sdist_name_given() -> list[object]:
    return wheel("pkg-1.0.zip")


def scenario_wheel_three_dashes() -> list[object]:
    return wheel("pkg-1.0-py3-none.whl")


def scenario_wheel_six_dashes() -> list[object]:
    return wheel("pkg-1.0-1-py3-none-any-extra.whl")


def scenario_wheel_four_dashes_all_parts_empty() -> list[object]:
    return wheel("----.whl")


def scenario_wheel_five_dashes_only_name_given() -> list[object]:
    return wheel("pkg-----.whl")


def scenario_wheel_name_with_hyphen_escaped_as_double_underscore() -> list[object]:
    return wheel("my__pkg-1.0-py3-none-any.whl")


def scenario_wheel_name_with_plus_sign() -> list[object]:
    return wheel("my+pkg-1.0-py3-none-any.whl")


def scenario_wheel_name_with_path_separator_and_build() -> list[object]:
    return wheel("dist/pkg-1.0-1-py3-none-any.whl")


def scenario_wheel_version_empty_with_build() -> list[object]:
    return wheel("pkg--1-py3-none-any.whl")


def scenario_wheel_version_with_trailing_dot() -> list[object]:
    return wheel("pkg-1.0.-py3-none-any.whl")


def scenario_wheel_build_starting_with_letter() -> list[object]:
    return wheel("pkg-1.0-b1-py3-none-any.whl")


def scenario_wheel_build_fullwidth_digit() -> list[object]:
    return wheel("pkg-1.0-\uff11-py3-none-any.whl")


def scenario_wheel_same_file_parsed_twice() -> list[object]:
    filename = "pkg-1.0-1a-py2.py3-none-any.whl"
    first = wheel(filename)
    second = wheel(filename, validate_order=True)
    return [first, second, first == second]


def scenario_wheel_valid_after_invalid() -> list[object]:
    results: list[object] = []
    try:
        wheel("pkg-1.0-py3.py2-none-any.whl", validate_order=True)
    except ValueError as exc:
        results.append(type(exc).__name__ + ": " + str(exc))
    results.append(wheel("pkg-1.0-py3.py2-none-any.whl"))
    return results


def scenario_sdist_tar_gz() -> list[str]:
    return sdist("requests-2.31.0.tar.gz")


def scenario_sdist_zip_with_upper_case_name() -> list[str]:
    return sdist("Zope.Interface-6.0.zip")


def scenario_sdist_name_with_many_dashes() -> list[str]:
    return sdist("a-b--c---d-1.tar.gz")


def scenario_sdist_name_with_double_underscore() -> list[str]:
    return sdist("my__pkg-1.0.tar.gz")


def scenario_sdist_name_with_space_and_plus() -> list[str]:
    return sdist("my pkg+x-1.0.zip")


def scenario_sdist_name_only_underscore() -> list[str]:
    return sdist("_-3.zip")


def scenario_sdist_version_with_epoch_pre_and_local() -> list[str]:
    return sdist("pkg-2!1.0.0RC1+Cpu.7.tar.gz")


def scenario_sdist_version_alternate_spelling() -> list[str]:
    return sdist("pkg-V1.0.0.Alpha2.zip")


def scenario_sdist_wheel_like_name() -> list[str]:
    return sdist("pkg-1.0-py3-none-1.tar.gz")


def scenario_sdist_tar_gz_inside_zip_name() -> list[str]:
    return sdist("pkg-1.0.tar.gz.zip")


def scenario_sdist_only_tar_gz_extension() -> list[str]:
    return sdist(".tar.gz")


def scenario_sdist_only_dash_before_tar_gz() -> list[str]:
    return sdist("-.tar.gz")


def scenario_sdist_two_dashes_before_zip() -> list[str]:
    return sdist("--.zip")


def scenario_sdist_empty_version() -> list[str]:
    return sdist("pkg-.tar.gz")


def scenario_sdist_version_with_underscore_separator() -> list[str]:
    return sdist("pkg_1.0.tar.gz")


def scenario_sdist_tgz_extension() -> list[str]:
    return sdist("pkg-1.0.tgz")


def scenario_sdist_tar_xz_extension() -> list[str]:
    return sdist("pkg-1.0.tar.xz")


def scenario_sdist_extension_in_mixed_case() -> list[str]:
    return sdist("pkg-1.0.Zip")


def scenario_sdist_wheel_name_given() -> list[str]:
    return sdist("pkg-1.0-py3-none-any.whl")


def scenario_sdist_version_with_newline() -> list[str]:
    return sdist("pkg-1.0\n.zip")


def scenario_sdist_valid_after_invalid() -> list[object]:
    results: list[object] = []
    try:
        sdist("pkg-latest.zip")
    except ValueError as exc:
        results.append(type(exc).__name__ + ": " + str(exc))
    results.append(sdist("pkg-1.zip"))
    results.append(sdist("pkg-1.zip") == sdist("pkg-1.tar.gz"))
    return results
