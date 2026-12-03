# ruff: noqa: INP001
"""Tests of the program ``tasks/licenses.py``.

The program downloads the SPDX license list and writes the license table
module ``src/packaging/licenses/_spdx.py`` of the checkout it is run in.  The
tests run a copy of the program inside a scratch checkout, so that the table
of the real project is never written, and they answer its downloads with a
stand-in for ``httpx`` (the client the project installs for this program), so
that no test touches the network.
"""

from __future__ import annotations

import os
import pathlib
import runpy
import shutil
import sys
import tempfile
import types
from typing import TYPE_CHECKING, final

import pytest

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping, Sequence

PROGRAM = pathlib.Path(__file__).resolve().parents[3] / "tasks" / "licenses.py"

RELEASE_URL = "https://api.github.com/repos/spdx/license-list-data/releases/latest"
LIST_URL = "https://raw.githubusercontent.com/spdx/license-list-data/{}/json/{}.json"

HEADER = [
    "",
    "from __future__ import annotations",
    "",
    "from typing import TypedDict",
    "",
    "class SPDXLicense(TypedDict):",
    "    id: str",
    "    deprecated: bool",
    "",
    "class SPDXException(TypedDict):",
    "    id: str",
    "    deprecated: bool",
    "",
    "",
]

SEED = "SEED = 'left by an earlier run'\n"


class StubStatusError(Exception):
    pass


@final
class StubResponse:
    def __init__(self, url: str, payloads: Mapping[str, object]) -> None:
        self.url = url
        self.found = url in payloads
        self.status_code = 200 if self.found else 404
        self.payload = payloads.get(url, {"message": "Not Found"})

    def raise_for_status(self) -> StubResponse:
        if not self.found:
            raise StubStatusError(self.url)
        return self

    def json(self) -> object:
        return self.payload


@final
class StubClient:
    def __init__(self, requested: list[str], payloads: Mapping[str, object]) -> None:
        self.requested = requested
        self.payloads = payloads

    def get(self, url: str, **kwargs: object) -> StubResponse:
        self.requested.append(url)
        return StubResponse(url, self.payloads)

    def close(self) -> None:
        """Nothing is held open."""

    def __enter__(self) -> StubClient:
        return self

    def __exit__(self, *exc_info: object) -> None:
        """Nothing is held open."""


class StubHttpx(types.ModuleType):
    def __init__(self, payloads: Mapping[str, object]) -> None:
        super().__init__("httpx")
        self.payloads = payloads
        self.requested: list[str] = []
        self.Client = self.client
        self.HTTPTransport = self.transport
        self.HTTPError = StubStatusError
        self.HTTPStatusError = StubStatusError

    def client(self, *args: object, **kwargs: object) -> StubClient:
        return StubClient(self.requested, self.payloads)

    def transport(self, *args: object, **kwargs: object) -> object:
        return object()

    def get(self, url: str, **kwargs: object) -> StubResponse:
        return self.client().get(url)


def spdx_payloads(
    tag: str,
    licenses: Sequence[tuple[str, bool]],
    exceptions: Sequence[tuple[str, bool]],
) -> dict[str, object]:
    return {
        RELEASE_URL: {"tag_name": tag, "name": f"Version {tag[1:]}", "draft": False},
        LIST_URL.format(tag, "licenses"): {
            "licenseListVersion": tag[1:],
            "licenses": [
                {
                    "reference": f"https://spdx.org/licenses/{license_id}.html",
                    "isDeprecatedLicenseId": deprecated,
                    "name": f"The {license_id} license",
                    "licenseId": license_id,
                    "seeAlso": [],
                    "isOsiApproved": True,
                }
                for license_id, deprecated in licenses
            ],
            "releaseDate": "2025-07-01T00:00:00Z",
        },
        LIST_URL.format(tag, "exceptions"): {
            "licenseListVersion": tag[1:],
            "exceptions": [
                {
                    "reference": f"./{exception_id}.json",
                    "isDeprecatedLicenseId": deprecated,
                    "name": f"The {exception_id} exception",
                    "licenseExceptionId": exception_id,
                    "seeAlso": [],
                }
                for exception_id, deprecated in exceptions
            ],
            "releaseDate": "2025-07-01T00:00:00Z",
        },
    }


def table_path(checkout: pathlib.Path) -> pathlib.Path:
    return checkout / "src" / "packaging" / "licenses" / "_spdx.py"


def seed_table(checkout: pathlib.Path) -> None:
    table_path(checkout).parent.mkdir(parents=True, exist_ok=True)
    with open(table_path(checkout), "w", encoding="utf-8", newline="") as file:
        file.write(SEED)


def table_text(checkout: pathlib.Path) -> str:
    with open(table_path(checkout), encoding="utf-8", newline="") as file:
        return file.read()


def table_lines(checkout: pathlib.Path) -> list[str]:
    return table_text(checkout).splitlines()


def run_program(checkout: pathlib.Path, payloads: Mapping[str, object]) -> list[str]:
    """Run a copy of the program in ``checkout``; return the URLs it asked for."""
    script = checkout / "tasks" / "licenses.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    table_path(checkout).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(PROGRAM, script)

    stub = StubHttpx(payloads)
    saved_module = sys.modules.get("httpx")
    saved_argv = sys.argv
    saved_cwd = os.getcwd()
    sys.modules.update(httpx=stub)
    sys.argv = [str(script)]
    os.chdir(checkout)
    try:
        runpy.run_path(str(script), run_name="__main__")
    finally:
        os.chdir(saved_cwd)
        sys.argv = saved_argv
        sys.modules.pop("httpx", None)
        if saved_module is not None:
            sys.modules.update(httpx=saved_module)
    return stub.requested


@pytest.fixture
def checkout() -> Iterator[pathlib.Path]:
    with tempfile.TemporaryDirectory() as name:
        yield pathlib.Path(name).resolve()


def test_writes_table_module_text(checkout: pathlib.Path) -> None:
    payloads = spdx_payloads(
        "v9.8.7",
        [("MIT", False), ("Apache-2.0", False), ("GPL-2.0", True)],
        [("LLVM-exception", False), ("GCC-exception-2.0", True)],
    )

    run_program(checkout, payloads)

    assert table_lines(checkout) == [
        *HEADER,
        "VERSION = '9.8.7'",
        "",
        "LICENSES: dict[str, SPDXLicense] = {",
        "    'apache-2.0': {'id': 'Apache-2.0', 'deprecated': False},",
        "    'gpl-2.0': {'id': 'GPL-2.0', 'deprecated': True},",
        "    'mit': {'id': 'MIT', 'deprecated': False},",
        "}",
        "",
        "EXCEPTIONS: dict[str, SPDXException] = {",
        "    'gcc-exception-2.0': {'id': 'GCC-exception-2.0', 'deprecated': True},",
        "    'llvm-exception': {'id': 'LLVM-exception', 'deprecated': False},",
        "}",
    ]


def test_written_table_is_a_loadable_module(checkout: pathlib.Path) -> None:
    payloads = spdx_payloads(
        "v3.27.0",
        [("Zlib", False), ("bsd-3-clause", True), ("ISC", False)],
        [("WxWindows-exception-3.1", False), ("GCC-exception-2.0", True)],
    )

    run_program(checkout, payloads)
    table = runpy.run_path(str(table_path(checkout)))

    assert table["VERSION"] == "3.27.0"
    assert table["LICENSES"] == {
        "bsd-3-clause": {"id": "bsd-3-clause", "deprecated": True},
        "isc": {"id": "ISC", "deprecated": False},
        "zlib": {"id": "Zlib", "deprecated": False},
    }
    assert table["EXCEPTIONS"] == {
        "gcc-exception-2.0": {"id": "GCC-exception-2.0", "deprecated": True},
        "wxwindows-exception-3.1": {
            "id": "WxWindows-exception-3.1",
            "deprecated": False,
        },
    }
    # Entries are ordered by their lowercased key, not by the SPDX spelling
    # ("Zlib" sorts before "bsd-3-clause") and not as the download lists them.
    assert list(table["LICENSES"]) == ["bsd-3-clause", "isc", "zlib"]
    assert list(table["EXCEPTIONS"]) == [
        "gcc-exception-2.0",
        "wxwindows-exception-3.1",
    ]


def test_empty_lists_give_empty_tables(checkout: pathlib.Path) -> None:
    run_program(checkout, spdx_payloads("v1.0", [], []))

    assert table_lines(checkout) == [
        *HEADER,
        "VERSION = '1.0'",
        "",
        "LICENSES: dict[str, SPDXLicense] = {",
        "}",
        "",
        "EXCEPTIONS: dict[str, SPDXException] = {",
        "}",
    ]
    table = runpy.run_path(str(table_path(checkout)))
    assert table["LICENSES"] == {}
    assert table["EXCEPTIONS"] == {}


def test_single_entry_in_each_table(checkout: pathlib.Path) -> None:
    payloads = spdx_payloads("v2.0", [("0BSD", False)], [("389-exception", False)])

    run_program(checkout, payloads)

    assert table_lines(checkout)[len(HEADER) :] == [
        "VERSION = '2.0'",
        "",
        "LICENSES: dict[str, SPDXLicense] = {",
        "    '0bsd': {'id': '0BSD', 'deprecated': False},",
        "}",
        "",
        "EXCEPTIONS: dict[str, SPDXException] = {",
        "    '389-exception': {'id': '389-exception', 'deprecated': False},",
        "}",
    ]


@pytest.mark.parametrize(
    ("tag", "version"),
    [
        ("v3.27.0", "3.27.0"),
        ("v10.0.1", "10.0.1"),
        ("v3", "3"),
    ],
)
def test_downloads_the_lists_of_the_latest_release(
    checkout: pathlib.Path, tag: str, version: str
) -> None:
    requested = run_program(checkout, spdx_payloads(tag, [("MIT", False)], []))

    # The release is asked for first: its tag names the lists to download.
    assert requested[0] == RELEASE_URL
    base = f"https://raw.githubusercontent.com/spdx/license-list-data/{tag}/json"
    assert sorted(requested) == sorted(
        [RELEASE_URL, f"{base}/licenses.json", f"{base}/exceptions.json"]
    )
    assert runpy.run_path(str(table_path(checkout)))["VERSION"] == version


def test_failed_download_keeps_the_table_until_a_run_succeeds(
    checkout: pathlib.Path,
) -> None:
    complete = spdx_payloads("v4.5.6", [("MIT", False)], [("LLVM-exception", False)])
    exceptions_url = LIST_URL.format("v4.5.6", "exceptions")
    incomplete = {url: data for url, data in complete.items() if url != exceptions_url}
    seed_table(checkout)

    with pytest.raises(StubStatusError) as failure:
        run_program(checkout, incomplete)

    assert failure.value.args == (exceptions_url,)
    assert table_text(checkout) == SEED

    with pytest.raises(StubStatusError) as failure:
        run_program(checkout, {})

    assert failure.value.args == (RELEASE_URL,)
    assert table_text(checkout) == SEED

    run_program(checkout, complete)

    assert table_lines(checkout)[len(HEADER) :] == [
        "VERSION = '4.5.6'",
        "",
        "LICENSES: dict[str, SPDXLicense] = {",
        "    'mit': {'id': 'MIT', 'deprecated': False},",
        "}",
        "",
        "EXCEPTIONS: dict[str, SPDXException] = {",
        "    'llvm-exception': {'id': 'LLVM-exception', 'deprecated': False},",
        "}",
    ]


def test_second_run_replaces_the_whole_table(checkout: pathlib.Path) -> None:
    first = spdx_payloads(
        "v1.2.3",
        [("MIT", False), ("Zlib", False), ("ISC", True)],
        [("LLVM-exception", False), ("GCC-exception-2.0", False)],
    )
    second = spdx_payloads("v1.2.4", [("Zlib", True)], [])

    run_program(checkout, first)
    after_first = runpy.run_path(str(table_path(checkout)))
    run_program(checkout, second)

    assert after_first["VERSION"] == "1.2.3"
    assert sorted(after_first["LICENSES"]) == ["isc", "mit", "zlib"]
    assert sorted(after_first["EXCEPTIONS"]) == [
        "gcc-exception-2.0",
        "llvm-exception",
    ]
    assert table_lines(checkout) == [
        *HEADER,
        "VERSION = '1.2.4'",
        "",
        "LICENSES: dict[str, SPDXLicense] = {",
        "    'zlib': {'id': 'Zlib', 'deprecated': True},",
        "}",
        "",
        "EXCEPTIONS: dict[str, SPDXException] = {",
        "}",
    ]


def test_same_data_twice_writes_the_same_table(checkout: pathlib.Path) -> None:
    payloads = spdx_payloads("v7.0", [("MIT", False)], [("LLVM-exception", True)])

    run_program(checkout, payloads)
    first = table_text(checkout)
    run_program(checkout, payloads)

    assert first.splitlines()[len(HEADER)] == "VERSION = '7.0'"
    assert table_text(checkout) == first


@pytest.mark.parametrize(
    ("url", "broken"),
    [
        (RELEASE_URL, {"name": "Version 5.0"}),
        (
            LIST_URL.format("v5.0", "licenses"),
            {"licenses": [{"licenseId": "MIT", "name": "MIT License"}]},
        ),
        (
            LIST_URL.format("v5.0", "licenses"),
            {"licenses": [{"isDeprecatedLicenseId": False, "name": "MIT License"}]},
        ),
        (LIST_URL.format("v5.0", "licenses"), {"licenseListVersion": "5.0"}),
        (
            LIST_URL.format("v5.0", "exceptions"),
            {"exceptions": [{"licenseId": "LLVM-exception"}]},
        ),
        (LIST_URL.format("v5.0", "exceptions"), {"licenses": []}),
    ],
    ids=[
        "release-without-tag",
        "license-without-deprecation-flag",
        "license-without-id",
        "no-license-list",
        "exception-without-id",
        "no-exception-list",
    ],
)
def test_download_without_an_expected_field_is_rejected(
    checkout: pathlib.Path, url: str, broken: object
) -> None:
    payloads = spdx_payloads("v5.0", [("MIT", False)], [("LLVM-exception", False)])
    payloads.update({url: broken})
    seed_table(checkout)

    with pytest.raises(KeyError):
        run_program(checkout, payloads)

    assert table_text(checkout) == SEED
