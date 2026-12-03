from __future__ import annotations

import pathlib
from typing import Any

import httpx

LATEST_SPDX_GITHUB_RELEASE_URL = (
    "https://api.github.com/repos/spdx/license-list-data/releases/latest"
)
LICENSES_URL = (
    "https://raw.githubusercontent.com/spdx/license-list-data/v{}/json/licenses.json"
)
EXCEPTIONS_URL = (
    "https://raw.githubusercontent.com/spdx/license-list-data/v{}/json/exceptions.json"
)

HEADER = """
from __future__ import annotations

from typing import TypedDict

class SPDXLicense(TypedDict):
    id: str
    deprecated: bool

class SPDXException(TypedDict):
    id: str
    deprecated: bool


VERSION = {!r}

"""


def download_data(url: str) -> Any:
    response = httpx.Client(transport=httpx.HTTPTransport(retries=3)).get(url)
    response.raise_for_status()
    return response.json()


def table(declaration: str, url: str, list_key: str, id_key: str) -> str:
    entries = {
        item[id_key].lower(): {
            "id": item[id_key],
            "deprecated": item["isDeprecatedLicenseId"],
        }
        for item in download_data(url)[list_key]
    }
    rows = "".join(f"    {key!r}: {entries[key]!r},\n" for key in sorted(entries))
    return f"{declaration} = {{\n{rows}}}\n"


def main() -> None:
    version = download_data(LATEST_SPDX_GITHUB_RELEASE_URL)["tag_name"][1:]
    data_file = pathlib.Path(__file__).resolve().parent.parent.joinpath(
        "src", "packaging", "licenses", "_spdx.py"
    )
    data_file.write_text(
        HEADER.format(version)
        + table(
            "LICENSES: dict[str, SPDXLicense]",
            LICENSES_URL.format(version),
            "licenses",
            "licenseId",
        )
        + "\n"
        + table(
            "EXCEPTIONS: dict[str, SPDXException]",
            EXCEPTIONS_URL.format(version),
            "exceptions",
            "licenseExceptionId",
        ),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
