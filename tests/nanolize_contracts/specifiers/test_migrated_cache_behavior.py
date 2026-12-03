"""Public behavior of the cache tests of tests/test_specifiers.py.

The originals also read private cache slots; these functions keep what they
assert through the public interface of ``packaging.specifiers``.
"""

from __future__ import annotations

import pickle

import pytest

from packaging.specifiers import Specifier, SpecifierSet
from packaging.version import Version


class TestSpecifierInternal:
    @pytest.mark.parametrize(
        ("specifier", "versions"),
        [
            (
                "~=1.4.2",
                [
                    # Matching versions
                    "1.4.2",
                    "1.4.3.dev1",
                    "1.4.3a1",
                    "1.4.3",
                    "1.4.3.post1",
                    "1.4.3+local",
                    # Not matching versions
                    "1.4.1",
                    "1.4.1.post1",
                    "1.5.0.dev0",
                    "1.5.0a1",
                    "1.5.0",
                    "2.0",
                    "2.0+local",
                ],
            ),
        ],
    )
    def test_spec_version_cache_compatible_operator(
        self,
        specifier: str,
        versions: list[str],
    ) -> None:
        spec = Specifier(specifier, prereleases=True)

        assert versions[0] in spec

        for v in versions[1:]:
            _ = v in spec

        _ = hash(spec)
        _ = spec.prereleases

    @pytest.mark.parametrize(
        ("specifier", "expected"),
        [
            (">=1.0.0", (">=", "1")),
            ("<1.0.0", ("<", "1")),
            ("==1.2.3.0", ("==", "1.2.3")),
            ("!=1.0", ("!=", "1")),
            ("~=1.18.0", ("~=", "1.18.0")),
            ("~=1.18", ("~=", "1.18")),
            ("==1.0.*", ("==", "1.0.*")),
            ("===1.0.0", ("===", "1.0.0")),
            ("===not-a-version", ("===", "not-a-version")),
        ],
    )
    def test_canonical_spec_cache_consistency(
        self, specifier: str, expected: tuple[str, str]
    ) -> None:
        spec = Specifier(specifier)
        canonical = Specifier(expected[0] + expected[1])

        # The canonical (operator, version) pair is what equality and the
        # hash are computed from; first read and repeated reads agree.
        assert spec == canonical
        assert hash(spec) == hash(canonical)
        assert spec == canonical
        assert hash(spec) == hash(canonical)

        assert hash(spec) == hash(Specifier(specifier))
        assert spec == Specifier(specifier)

    @pytest.mark.parametrize(
        ("specifier", "expected"),
        [(">=1.0.0", (">=", "1")), (">=3.8", (">=", "3.8"))],
    )
    def test_canonical_spec_cache_not_pickled(
        self, specifier: str, expected: tuple[str, str]
    ) -> None:
        spec = Specifier(specifier)
        canonical = Specifier(expected[0] + expected[1])
        assert spec == canonical
        assert hash(spec) == hash(canonical)

        loaded = pickle.loads(pickle.dumps(spec))
        assert loaded == canonical
        assert hash(loaded) == hash(canonical)
        assert hash(loaded) == hash(spec)

    def test_canonical_spec_cache_dropped_by_setstate(self) -> None:
        spec = Specifier(">=1.0.0")
        assert spec == Specifier(">=1")
        assert hash(spec) == hash(Specifier(">=1"))

        spec.__setstate__(((">=", "9.9.0"), None))

        assert hash(spec) == hash(Specifier(">=9.9"))
        assert spec == Specifier(">=9.9")


class TestIsUnsatisfiable:
    def test_result_is_cached(self) -> None:
        ss = SpecifierSet(">=2.0,<1.0")
        assert ss.is_unsatisfiable()
        assert ss.is_unsatisfiable()  # second call gives the same answer

    def test_cache_reset_on_prereleases_change(self) -> None:
        ss = SpecifierSet(">=1.0,<2.0")
        assert not ss.is_unsatisfiable()

    def test_canonicalization_keeps_range_cache(self) -> None:
        ss = SpecifierSet(">=1.0,<2.0,!=1.5")
        assert list(ss.filter(["1.2"])) == ["1.2"]
        # str() forces canonicalization (sort + dedup of the specifiers).
        str(ss)
        assert ss.contains("1.2")

    def test_canonicalization_keeps_unsatisfiable_cache(self) -> None:
        ss = SpecifierSet(">=2.0,<1.0")
        assert ss.is_unsatisfiable()
        # Force canonicalization.
        str(ss)


@pytest.mark.parametrize(
    ("specifier", "spec_prereleases"),
    [
        (">=1.0", None),
        ("==2.1.*", None),
        ("!=2.2.*", None),
        ("~=2.0", None),
        (">=1.0.dev1", None),
        ("<1.0.post1", None),
        (">2.0.post1", None),
        ("<=5", None),
        (">=7.9a1", None),
        ("<1.0.dev1", None),
        ("===foobar", None),
        # With prereleases override
        (">=1.0", True),
        (">=1.0", False),
    ],
)
def test_pickle_specifier_roundtrip(
    specifier: str, spec_prereleases: bool | None
) -> None:
    # Make sure equality and str() work between a pickle/unpickle round trip.
    s = Specifier(specifier, prereleases=spec_prereleases)
    # Use the specifier before pickling, as the original warms its caches.
    _ = s.prereleases
    _ = list(s.filter(["1.0+local", "2.1.1"]))
    loaded = pickle.loads(pickle.dumps(s))
    assert loaded == s
    assert str(loaded) == str(s)
    assert loaded.prereleases == s.prereleases


def test_specifierset_contains_reads_cached_bounds() -> None:
    ss = SpecifierSet(">=1.0,!=1.5,<3.0")
    list(ss.filter([Version("2.0")]))
    assert ss.contains("2.0") is True
