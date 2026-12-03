"""Tag objects, parse_tag() and create_compatible_tags_selector()."""

from __future__ import annotations

import collections.abc
import copy
import pickle

import pytest

from packaging import tags
from packaging.tags import InvalidTag, Tag, TooManyTagsError, UnsortedTagsError


class TestTag:
    def test_components_are_lowercased(self) -> None:
        tag = Tag("CP39", "CP39M", "Win_AMD64")
        assert tag.interpreter == "cp39"
        assert tag.abi == "cp39m"
        assert tag.platform == "win_amd64"
        assert str(tag) == "cp39-cp39m-win_amd64"

    def test_equality_and_hash_follow_the_three_components(self) -> None:
        tag = Tag("py3", "none", "any")
        assert tag == Tag("PY3", "None", "ANY")
        assert hash(tag) == hash(Tag("PY3", "None", "ANY"))
        assert tag != Tag("py2", "none", "any")
        assert tag != Tag("py3", "abi3", "any")
        assert tag != Tag("py3", "none", "linux_x86_64")
        assert len({tag, Tag("PY3", "None", "ANY"), Tag("py2", "none", "any")}) == 2

    def test_not_equal_to_other_types(self) -> None:
        tag = Tag("py3", "none", "any")
        assert (tag == "py3-none-any") is False
        assert (tag != ("py3", "none", "any")) is True

    def test_repr_holds_the_string_form(self) -> None:
        text = repr(Tag("Py3", "none", "any"))
        assert text.startswith("<py3-none-any @ ")
        assert text.endswith(">")

    def test_getstate_is_the_triple(self) -> None:
        assert Tag("CP39", "cp39", "Linux_x86_64").__getstate__() == (
            "cp39",
            "cp39",
            "linux_x86_64",
        )

    def test_setstate_replaces_components_and_hash(self) -> None:
        tag = Tag("py3", "none", "any")
        tag.__setstate__(("cp39", "cp39m", "linux_x86_64"))
        assert str(tag) == "cp39-cp39m-linux_x86_64"
        assert (tag.interpreter, tag.abi, tag.platform) == (
            "cp39",
            "cp39m",
            "linux_x86_64",
        )
        assert tag == Tag("cp39", "cp39m", "linux_x86_64")
        assert hash(tag) == hash(Tag("cp39", "cp39m", "linux_x86_64"))
        assert tag != Tag("py3", "none", "any")
        # A state of the format of packaging <= 26.1: its hash is not taken over.
        tag.__setstate__(
            (
                None,
                {
                    "_interpreter": "PP310",
                    "_abi": "PyPy310_pp73",
                    "_platform": "Win_AMD64",
                    "_hash": 1,
                },
            )
        )
        assert tag.__getstate__() == ("pp310", "pypy310_pp73", "win_amd64")
        assert tag == Tag("pp310", "pypy310_pp73", "win_amd64")
        assert hash(tag) == hash(Tag("pp310", "pypy310_pp73", "win_amd64"))

    @pytest.mark.parametrize(
        "state",
        [
            12345,
            None,
            "py3-none-any",
            ["py3", "none", "any"],
            (),
            (1, 2, 3),
            ("py3", "none"),
            ("py3", "none", "any", "extra"),
            (None, {"_interpreter": "cp39", "_abi": "cp39"}),
            (None, {"_interpreter": 123, "_abi": "cp39", "_platform": "linux"}),
        ],
    )
    def test_setstate_rejects_and_leaves_the_tag_as_it_was(self, state: object) -> None:
        tag = Tag("py3", "none", "any")
        with pytest.raises(TypeError) as excinfo:
            tag.__setstate__(state)
        assert str(excinfo.value) == f"Cannot restore Tag from {state!r}"
        assert str(tag) == "py3-none-any"
        assert tag == Tag("py3", "none", "any")
        assert hash(tag) == hash(Tag("py3", "none", "any"))

    @pytest.mark.parametrize("protocol", range(pickle.HIGHEST_PROTOCOL + 1))
    def test_pickle_and_copy_round_trip(self, protocol: int) -> None:
        tag = Tag("cp312", "cp312", "manylinux_2_17_x86_64")
        for loaded in (
            pickle.loads(pickle.dumps(tag, protocol)),
            copy.copy(tag),
            copy.deepcopy(tag),
        ):
            assert isinstance(loaded, Tag)
            assert loaded == tag
            assert hash(loaded) == hash(tag)
            assert str(loaded) == "cp312-cp312-manylinux_2_17_x86_64"
            assert {loaded: 1}[tag] == 1


class TestParseTag:
    def test_single_tag(self) -> None:
        result = tags.parse_tag("py3-none-any")
        assert isinstance(result, frozenset)
        assert result == {Tag("py3", "none", "any")}

    def test_tag_is_lowercased(self) -> None:
        assert tags.parse_tag("CP39-CP39-Win_AMD64") == {Tag("cp39", "cp39", "win_amd64")}

    def test_compressed_set_is_the_product_of_its_components(self) -> None:
        result = tags.parse_tag("py2.py3-none.abi3-plat1.plat2")
        assert result == {
            Tag("py2", "none", "plat1"),
            Tag("py2", "none", "plat2"),
            Tag("py2", "abi3", "plat1"),
            Tag("py2", "abi3", "plat2"),
            Tag("py3", "none", "plat1"),
            Tag("py3", "none", "plat2"),
            Tag("py3", "abi3", "plat1"),
            Tag("py3", "abi3", "plat2"),
        }
        assert len(result) == 8
        assert sorted(str(tag) for tag in result) == [
            "py2-abi3-plat1",
            "py2-abi3-plat2",
            "py2-none-plat1",
            "py2-none-plat2",
            "py3-abi3-plat1",
            "py3-abi3-plat2",
            "py3-none-plat1",
            "py3-none-plat2",
        ]

    def test_repeated_member_gives_one_tag(self) -> None:
        assert tags.parse_tag("py3.py3-none-any") == {Tag("py3", "none", "any")}

    def test_limit_on_each_side(self) -> None:
        compressed = "py2.py3-none-plat1.plat2.plat3"
        assert len(tags.parse_tag(compressed, limit=6)) == 6
        assert len(tags.parse_tag(compressed, limit=7)) == 6
        assert len(tags.parse_tag(compressed, limit=None)) == 6
        with pytest.raises(TooManyTagsError) as excinfo:
            tags.parse_tag(compressed, limit=5)
        assert str(excinfo.value) == (
            "Compressed tag set would generate 6 tags, exceeding limit 5"
        )

    def test_limit_zero_refuses_a_single_tag(self) -> None:
        with pytest.raises(TooManyTagsError) as excinfo:
            tags.parse_tag("py3-none-any", limit=0)
        assert str(excinfo.value) == (
            "Compressed tag set would generate 1 tags, exceeding limit 0"
        )
        assert tags.parse_tag("py3-none-any", limit=1) == {Tag("py3", "none", "any")}

    def test_limit_counts_repeated_members(self) -> None:
        with pytest.raises(TooManyTagsError) as excinfo:
            tags.parse_tag("py3.py3-none-any", limit=1)
        assert str(excinfo.value) == (
            "Compressed tag set would generate 2 tags, exceeding limit 1"
        )

    def test_negative_limit(self) -> None:
        with pytest.raises(ValueError, match="limit must be non-negative") as excinfo:
            tags.parse_tag("py3-none-any", limit=-1)
        assert str(excinfo.value) == "limit must be non-negative"
        assert not isinstance(excinfo.value, (InvalidTag, TooManyTagsError))

    @pytest.mark.parametrize(
        ("tag", "component"),
        [
            ("py3.py2-none-any", "py3.py2"),
            ("py3-none.abi3-any", "none.abi3"),
            ("py3-none-plat2.plat1", "plat2.plat1"),
        ],
    )
    def test_validate_order(self, tag: str, component: str) -> None:
        assert len(tags.parse_tag(tag)) == 2
        assert len(tags.parse_tag(tag, validate_order=False)) == 2
        with pytest.raises(UnsortedTagsError) as excinfo:
            tags.parse_tag(tag, validate_order=True)
        assert str(excinfo.value) == (
            f"Tag component {component!r} is not in sorted order per PEP 425"
        )

    def test_validate_order_accepts_sorted_components(self) -> None:
        result = tags.parse_tag("py2.py3-abi3.none-plat1.plat2", validate_order=True)
        assert len(result) == 8
        assert Tag("py3", "abi3", "plat2") in result

    @pytest.mark.parametrize(
        ("tag", "component"),
        [
            ("", ""),
            ("py3--any", ""),
            ("-none-any", ""),
            ("py3-none-", ""),
            ("py3.-none-any", "py3."),
            ("py3-none-.any", ".any"),
            ("py3-a..b-any", "a..b"),
        ],
    )
    def test_empty_component(self, tag: str, component: str) -> None:
        with pytest.raises(InvalidTag) as excinfo:
            tags.parse_tag(tag)
        assert str(excinfo.value) == (
            f"Tag {tag!r} has an empty component: {component!r}"
        )

    @pytest.mark.parametrize("tag", ["py3", "py3-none", "py3-none-any-extra"])
    def test_component_count(self, tag: str) -> None:
        with pytest.raises(InvalidTag) as excinfo:
            tags.parse_tag(tag)
        assert str(excinfo.value) == f"Tag {tag!r} must have exactly three components"

    @pytest.mark.parametrize(
        ("tag", "interpreter"),
        [
            ("3py-none-any", "3py"),
            ("py+3-none-any", "py+3"),
            ("py3.c p-none-any", "c p"),
        ],
    )
    def test_invalid_interpreter(self, tag: str, interpreter: str) -> None:
        with pytest.raises(InvalidTag) as excinfo:
            tags.parse_tag(tag)
        assert str(excinfo.value) == (
            f"Tag {tag!r} has an invalid interpreter: {interpreter!r}"
        )

    def test_errors_are_value_errors(self) -> None:
        with pytest.raises(ValueError, match="exactly three components") as excinfo:
            tags.parse_tag("py3-none")
        assert isinstance(excinfo.value, InvalidTag)
        with pytest.raises(ValueError, match="exceeding limit 0") as excinfo:
            tags.parse_tag("py3-none-any", limit=0)
        assert isinstance(excinfo.value, TooManyTagsError)
        with pytest.raises(ValueError, match="not in sorted order") as excinfo:
            tags.parse_tag("b.a-none-any", validate_order=True)
        assert isinstance(excinfo.value, UnsortedTagsError)


def platform_tag(name: str) -> Tag:
    return Tag("py3", "none", name)


class TestCompatibleTagsSelector:
    def test_orders_things_by_their_best_supported_tag(self) -> None:
        selector = tags.create_compatible_tags_selector(
            [platform_tag("t1"), platform_tag("t2"), platform_tag("t3")]
        )
        things = [
            ("third", {platform_tag("t3")}),
            ("none", {platform_tag("t9")}),
            ("first", {platform_tag("t9"), platform_tag("t1")}),
            ("second", tags.parse_tag("py3-none-t2.t3")),
            ("empty", set()),
        ]
        result = selector(things)
        assert isinstance(result, collections.abc.Iterator)
        assert list(result) == ["first", "second", "third"]

    def test_things_of_one_rank_keep_their_order(self) -> None:
        selector = tags.create_compatible_tags_selector(
            [platform_tag("t1"), platform_tag("t2")]
        )
        things = [
            ("b", {platform_tag("t2")}),
            ("a", {platform_tag("t2")}),
            ("d", {platform_tag("t1")}),
            ("c", {platform_tag("t1")}),
        ]
        assert list(selector(things)) == ["d", "c", "b", "a"]

    def test_repeated_supported_tag_keeps_its_first_place(self) -> None:
        selector = tags.create_compatible_tags_selector(
            [platform_tag("t1"), platform_tag("t2"), platform_tag("t1")]
        )
        things = [("two", {platform_tag("t2")}), ("one", {platform_tag("t1")})]
        assert list(selector(things)) == ["one", "two"]

    def test_selector_is_used_again_and_takes_iterators(self) -> None:
        selector = tags.create_compatible_tags_selector(
            iter([platform_tag("t1"), platform_tag("t2")])
        )
        first = list(
            selector(iter([(2, {platform_tag("t2")}), (1, {platform_tag("t1")})]))
        )
        second = list(selector([(3, {platform_tag("t3")}), (2, {platform_tag("t2")})]))
        third = list(selector([]))
        assert first == [1, 2]
        assert second == [2]
        assert third == []

    def test_no_supported_tags_selects_nothing(self) -> None:
        selector = tags.create_compatible_tags_selector([])
        assert list(selector([("a", {platform_tag("t1")})])) == []
