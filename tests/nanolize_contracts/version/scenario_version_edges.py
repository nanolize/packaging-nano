"""Inputs at the edges of version parsing, building and replacing."""

from __future__ import annotations

from packaging.version import Version, normalize_pre, parse


def describe(v: Version) -> dict[str, object]:
    return {
        "str": str(v),
        "repr": repr(v),
        "epoch": v.epoch,
        "release": v.release,
        "pre": v.pre,
        "post": v.post,
        "dev": v.dev,
        "local": v.local,
        "public": v.public,
        "base_version": v.base_version,
        "flags": (v.is_prerelease, v.is_postrelease, v.is_devrelease),
        "major_minor_micro": (v.major, v.minor, v.micro),
        "state": v.__getstate__(),
    }


def scenario_parse_everything_uppercase_with_separators():
    return describe(parse("V2!01.002-PREVIEW_3-REV.4_DEV-5+Ab-0C_007"))


def scenario_parse_implicit_post_number_then_dev():
    return describe(Version("1.0-7.dev"))


def scenario_parse_zero_only():
    return describe(Version("0"))


def scenario_parse_many_release_segments_with_zeros():
    return describe(Version("0.0.0.0.10.0"))


def scenario_parse_surrounding_whitespace_tabs_and_newlines():
    return describe(Version("\t\n 1.2rc1 \r\n"))


def scenario_parse_local_only_digits_with_leading_zeros():
    return describe(Version("1+0010.0x1"))


def scenario_parse_large_epoch_and_numbers():
    return describe(Version("2026!20261202.0b99999999999999999999"))


def scenario_parse_empty_string():
    return Version("")


def scenario_parse_inner_whitespace():
    return Version("1 .0")


def scenario_parse_local_with_trailing_separator():
    return Version("1.0+abc.")


def scenario_parse_epoch_without_release():
    return parse("3!")


def scenario_parse_pre_release_given_twice():
    return parse("1.0a1b2")


def scenario_parse_a_list_instead_of_a_string():
    return Version(["1", "0"])


def scenario_from_parts_all_parts_with_spelled_out_pre():
    return describe(
        Version.from_parts(
            epoch=3, release=(0, 0), pre=("Beta", 0), post=0, dev=0, local="Ubuntu-01"
        )
    )


def scenario_from_parts_release_of_a_list():
    return Version.from_parts(release=[1, 2])


def scenario_from_parts_pre_with_a_post_letter():
    return Version.from_parts(release=(1,), pre=("post", 1))


def scenario_from_parts_local_with_a_plus():
    return Version.from_parts(release=(1,), local="+abc")


def scenario_replace_each_part_in_turn():
    v = Version("1.2")
    steps = [str(v)]
    for change in (
        {"epoch": 4},
        {"pre": ("pre", 1)},
        {"post": 2},
        {"dev": 3},
        {"local": "L.04"},
        {"release": (5, 0, 0)},
        {"pre": None, "dev": None},
        {"epoch": None, "post": None, "local": None},
    ):
        v = v.__replace__(**change)
        steps.append(str(v))
    return steps


def scenario_replace_pre_with_a_three_item_tuple():
    return Version("1.0").__replace__(pre=("a", 1, 2))


def scenario_replace_release_with_a_negative_number():
    return Version("1.0").__replace__(release=(1, -2))


def scenario_replace_local_with_a_number():
    return Version("1.0").__replace__(local=5)


def scenario_setstate_then_compare_hash_and_print():
    v = Version("1.0")
    before = (str(v), hash(v) == hash(Version("1.0")))
    v.__setstate__((0, (3, 0), ("b", 2), None, ("dev", 1), None))
    return [
        before,
        str(v),
        repr(v),
        v == Version("3.0b2.dev1"),
        hash(v) == hash(Version("3b2.dev1")),
        v > Version("1.0"),
        v.is_prerelease,
        v.__getstate__(),
    ]


def scenario_setstate_with_a_string():
    v = Version("1.0")
    v.__setstate__("2.0")
    return str(v)


def scenario_setstate_with_a_five_item_tuple():
    v = Version("1.0")
    v.__setstate__((0, (1,), None, None, None))
    return str(v)


def scenario_sort_mixed_spellings_and_locals():
    texts = [
        "1.0+ubuntu.2",
        "1.0-1",
        "1.0.0",
        "1.0rc1",
        "1.0+2",
        "1.0.dev5",
        "1.0a2.dev1",
        "0!1.0.post1.dev0",
        "1!0.0.1",
        "1.0+ubuntu",
        "1.0b1.post1",
        "1.0+UBUNTU.a",
        "1.0c1.dev1",
        "1.0.post1+x",
    ]
    return [str(v) for v in sorted(Version(t) for t in texts)]


def scenario_equality_with_strings_numbers_and_none():
    v = Version("1.0")
    return [v == "1.0", v != "1.0", v == 1.0, v != None, v == None]  # noqa: E711


def scenario_normalize_pre_spellings():
    letters = ["ALPHA", "Beta", "C", "Pre", "PREVIEW", "RC", "R", "Rev", "DEV", "Final", " a ", ""]
    return [normalize_pre(letter) for letter in letters]
