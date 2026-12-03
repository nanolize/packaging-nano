# ruff: noqa: INP001
"""Scenarios of the program ``tasks/licenses.py``.

Each scenario runs a copy of the program inside the scratch directory it is
given, so that the license table of the real project is never written, and
answers its downloads with a stand-in for ``httpx`` (the client the project
installs for this program), so that nothing touches the network.  A scenario
shows the lines of the table module the program wrote, the URLs it asked for,
or the error it ended with.
"""

from __future__ import annotations

import os
import pathlib
import runpy
import shutil
import sys
import types
from typing import TYPE_CHECKING, final

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

PROGRAM = pathlib.Path(__file__).resolve().parents[3] / "tasks" / "licenses.py"

RELEASE_URL = "https://api.github.com/repos/spdx/license-list-data/releases/latest"
LIST_URL = "https://raw.githubusercontent.com/spdx/license-list-data/{}/json/{}.json"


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
    licenses: Sequence[tuple[str, object]],
    exceptions: Sequence[tuple[str, object]],
) -> dict[str, object]:
    return {
        RELEASE_URL: {"tag_name": tag, "name": f"Version {tag[1:]}"},
        LIST_URL.format(tag, "licenses"): {
            "licenseListVersion": tag[1:],
            "licenses": [
                {
                    "isDeprecatedLicenseId": deprecated,
                    "name": f"The {license_id} license",
                    "licenseId": license_id,
                    "seeAlso": [],
                }
                for license_id, deprecated in licenses
            ],
        },
        LIST_URL.format(tag, "exceptions"): {
            "licenseListVersion": tag[1:],
            "exceptions": [
                {
                    "isDeprecatedLicenseId": deprecated,
                    "name": f"The {exception_id} exception",
                    "licenseExceptionId": exception_id,
                    "seeAlso": [],
                }
                for exception_id, deprecated in exceptions
            ],
        },
    }


def table_path(checkout: pathlib.Path) -> pathlib.Path:
    return checkout / "src" / "packaging" / "licenses" / "_spdx.py"


def table_lines(checkout: pathlib.Path) -> list[str]:
    with open(table_path(checkout), encoding="utf-8", newline="") as file:
        return file.read().splitlines()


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


def scenario_three_licenses_two_exceptions(tmp_path: pathlib.Path) -> list[str]:
    payloads = spdx_payloads(
        "v3.27.0",
        [("MIT", False), ("Apache-2.0", False), ("GPL-2.0", True)],
        [("LLVM-exception", False), ("GCC-exception-2.0", True)],
    )
    run_program(tmp_path, payloads)
    return table_lines(tmp_path)


def scenario_empty_license_and_exception_lists(tmp_path: pathlib.Path) -> list[str]:
    run_program(tmp_path, spdx_payloads("v1.0", [], []))
    return table_lines(tmp_path)


def scenario_licenses_listed_in_reverse_order(tmp_path: pathlib.Path) -> list[str]:
    payloads = spdx_payloads(
        "v2.5",
        [("Zlib", False), ("bsd-3-clause", False), ("MIT-0", False), ("MIT", False)],
        [("u-boot-exception-2.0", False), ("Bison-exception-2.2", False)],
    )
    run_program(tmp_path, payloads)
    return table_lines(tmp_path)


def scenario_license_ids_differing_only_in_case(tmp_path: pathlib.Path) -> list[str]:
    payloads = spdx_payloads(
        "v2.6",
        [("MIT", False), ("mit", True), ("Mit", False)],
        [("LLVM-exception", True), ("llvm-EXCEPTION", False)],
    )
    run_program(tmp_path, payloads)
    return table_lines(tmp_path)


def scenario_same_id_as_license_and_as_exception(tmp_path: pathlib.Path) -> list[str]:
    payloads = spdx_payloads("v2.7", [("Shared-1.0", False)], [("Shared-1.0", True)])
    run_program(tmp_path, payloads)
    return table_lines(tmp_path)


def scenario_license_id_with_an_apostrophe(tmp_path: pathlib.Path) -> list[str]:
    payloads = spdx_payloads("v2.8", [("Writer's-1.0", False)], [])
    run_program(tmp_path, payloads)
    return table_lines(tmp_path)


def scenario_license_id_with_a_non_ascii_letter(tmp_path: pathlib.Path) -> list[str]:
    payloads = spdx_payloads("v2.9", [(f"Caf{chr(233)}-1.0", False)], [])
    run_program(tmp_path, payloads)
    return table_lines(tmp_path)


def scenario_deprecation_flag_given_as_null(tmp_path: pathlib.Path) -> list[str]:
    payloads = spdx_payloads("v3.0", [("MIT", None)], [("LLVM-exception", None)])
    run_program(tmp_path, payloads)
    return table_lines(tmp_path)


def scenario_tag_with_a_release_candidate_suffix(tmp_path: pathlib.Path) -> list[str]:
    requested = run_program(tmp_path, spdx_payloads("v3.28.0-rc1", [], []))
    return [*sorted(requested), *table_lines(tmp_path)]


def scenario_urls_requested_for_tag_v3_27_0(tmp_path: pathlib.Path) -> list[str]:
    payloads = spdx_payloads("v3.27.0", [("MIT", False)], [("LLVM-exception", False)])
    return sorted(run_program(tmp_path, payloads))


def scenario_second_run_with_a_shorter_list(tmp_path: pathlib.Path) -> list[str]:
    first = spdx_payloads(
        "v1.2.3",
        [("MIT", False), ("Zlib", False), ("ISC", True)],
        [("LLVM-exception", False)],
    )
    run_program(tmp_path, first)
    run_program(tmp_path, spdx_payloads("v1.2.4", [("Zlib", True)], []))
    return table_lines(tmp_path)


def scenario_same_data_run_twice(tmp_path: pathlib.Path) -> list[str]:
    payloads = spdx_payloads("v7.0", [("MIT", False)], [("LLVM-exception", True)])
    run_program(tmp_path, payloads)
    run_program(tmp_path, payloads)
    return table_lines(tmp_path)


def scenario_release_without_tag_name(tmp_path: pathlib.Path) -> list[str]:
    payloads = spdx_payloads("v5.0", [("MIT", False)], [])
    payloads.update({RELEASE_URL: {"name": "Version 5.0"}})
    return run_program(tmp_path, payloads)


def scenario_license_entry_without_license_id(tmp_path: pathlib.Path) -> list[str]:
    payloads = spdx_payloads("v5.0", [("MIT", False)], [])
    broken = {"licenses": [{"isDeprecatedLicenseId": False, "name": "MIT License"}]}
    payloads.update({LIST_URL.format("v5.0", "licenses"): broken})
    return run_program(tmp_path, payloads)


def scenario_license_entry_without_deprecation_flag(
    tmp_path: pathlib.Path,
) -> list[str]:
    payloads = spdx_payloads("v5.0", [("MIT", False)], [])
    broken = {"licenses": [{"licenseId": "MIT", "name": "MIT License"}]}
    payloads.update({LIST_URL.format("v5.0", "licenses"): broken})
    return run_program(tmp_path, payloads)


def scenario_exception_entry_without_exception_id(tmp_path: pathlib.Path) -> list[str]:
    payloads = spdx_payloads("v5.0", [("MIT", False)], [])
    broken = {"exceptions": [{"isDeprecatedLicenseId": False, "licenseId": "X"}]}
    payloads.update({LIST_URL.format("v5.0", "exceptions"): broken})
    return run_program(tmp_path, payloads)


def scenario_exception_list_not_found(tmp_path: pathlib.Path) -> list[str]:
    payloads = spdx_payloads("v5.0", [("MIT", False)], [])
    payloads.pop(LIST_URL.format("v5.0", "exceptions"))
    return run_program(tmp_path, payloads)


def scenario_latest_release_not_found(tmp_path: pathlib.Path) -> list[str]:
    return run_program(tmp_path, {})
