"""Inputs for tasks/check_frozen_revs.py that are decided without a remote.

Each function writes one configuration, runs the program as ``__main__`` and
returns what it exits with; what the program prints is recorded with it.
"""

from __future__ import annotations

import runpy
import sys
from pathlib import Path

PROGRAM = Path(__file__).resolve().parents[3] / "tasks" / "check_frozen_revs.py"

SHA = "2db69f40494cc912ede966160695ede82eb6ebac"


def run_program(args: list[str]) -> object:
    saved = sys.argv
    sys.argv = [str(PROGRAM), *args]
    try:
        runpy.run_path(str(PROGRAM), run_name="__main__")
    except SystemExit as exc:
        return exc.code
    finally:
        sys.argv = saved
    return "returned without exiting"


def check(tmp_path: Path, text: str) -> object:
    config = tmp_path / ".pre-commit-config.yaml"
    config.write_text(text, encoding="utf-8", newline="\n")
    return run_program([str(config)])


def scenario_config_file_does_not_exist(tmp_path: Path) -> object:
    return run_program([str(tmp_path / "absent.yaml")])


def scenario_repos_key_is_an_empty_list(tmp_path: Path) -> object:
    return check(tmp_path, "repos: []\n")


def scenario_mapping_without_repos_key(tmp_path: Path) -> object:
    return check(tmp_path, "default_stages: [pre-commit]\n")


def scenario_full_sha_without_any_comment(tmp_path: Path) -> object:
    return check(
        tmp_path,
        f"repos:\n  - repo: https://example.invalid/a\n    rev: {SHA}\n",
    )


def scenario_full_sha_in_flow_style_mapping(tmp_path: Path) -> object:
    return check(
        tmp_path,
        f"repos: [{{repo: 'https://example.invalid/a', rev: {SHA}}}]\n",
    )


def scenario_full_sha_with_comment_that_is_not_frozen(tmp_path: Path) -> object:
    return check(
        tmp_path,
        "repos:\n"
        "  - repo: https://example.invalid/a\n"
        f"    rev: {SHA}  # latest release\n",
    )


def scenario_full_sha_with_upper_case_frozen_comment(tmp_path: Path) -> object:
    return check(
        tmp_path,
        "repos:\n"
        "  - repo: https://example.invalid/a\n"
        f"    rev: {SHA}  # FROZEN: v1.0.0\n",
    )


def scenario_rev_is_a_version_tag(tmp_path: Path) -> object:
    return check(
        tmp_path,
        "repos:\n  - repo: https://example.invalid/a\n    rev: v0.10.1\n",
    )


def scenario_rev_is_a_version_tag_with_frozen_comment(tmp_path: Path) -> object:
    return check(
        tmp_path,
        "repos:\n"
        "  - repo: https://example.invalid/a\n"
        "    rev: v0.10.1  # frozen: v0.10.1\n",
    )


def scenario_rev_is_39_hex_characters(tmp_path: Path) -> object:
    return check(
        tmp_path,
        f"repos:\n  - repo: https://example.invalid/a\n    rev: {SHA[:39]}\n",
    )


def scenario_rev_is_41_hex_characters(tmp_path: Path) -> object:
    return check(
        tmp_path,
        f"repos:\n  - repo: https://example.invalid/a\n    rev: {SHA}a\n",
    )


def scenario_rev_is_upper_case_hex(tmp_path: Path) -> object:
    return check(
        tmp_path,
        f"repos:\n  - repo: https://example.invalid/a\n    rev: {SHA.upper()}\n",
    )


def scenario_rev_has_a_quote_in_it(tmp_path: Path) -> object:
    return check(
        tmp_path,
        'repos:\n  - repo: https://example.invalid/a\n    rev: "it\'s"\n',
    )


def scenario_rev_has_surrounding_spaces_in_quotes(tmp_path: Path) -> object:
    return check(
        tmp_path,
        f"repos:\n  - repo: https://example.invalid/a\n    rev: ' {SHA} '\n",
    )


def scenario_rev_is_an_empty_string(tmp_path: Path) -> object:
    return check(
        tmp_path,
        "repos:\n  - repo: https://example.invalid/a\n    rev: ''\n",
    )


def scenario_local_repo_without_rev(tmp_path: Path) -> object:
    return check(
        tmp_path,
        "repos:\n  - repo: local\n    hooks:\n      - id: check-frozen-revs\n",
    )


def scenario_local_repo_with_bad_rev(tmp_path: Path) -> object:
    return check(tmp_path, "repos:\n  - repo: local\n    rev: HEAD\n")


def scenario_entry_with_rev_but_no_repo(tmp_path: Path) -> object:
    return check(tmp_path, "repos:\n  - rev: v1\n    hooks: []\n")


def scenario_three_bad_revs_and_one_good(tmp_path: Path) -> object:
    return check(
        tmp_path,
        "repos:\n"
        "  - repo: https://example.invalid/c\n"
        "    rev: v3\n"
        "  - repo: https://example.invalid/a\n"
        f"    rev: {SHA}\n"
        "  - repo: https://example.invalid/b\n"
        f"    rev: {SHA[:8]}\n"
        "  - repo: https://example.invalid/c\n"
        "    rev: stable  # frozen: v3\n",
    )


def scenario_same_bad_config_checked_twice(tmp_path: Path) -> object:
    text = "repos:\n  - repo: https://example.invalid/a\n    rev: v1\n"
    return [check(tmp_path, text), check(tmp_path, text)]


def scenario_bad_config_then_fixed_config(tmp_path: Path) -> object:
    bad = "repos:\n  - repo: https://example.invalid/a\n    rev: v1\n"
    good = f"repos:\n  - repo: https://example.invalid/a\n    rev: {SHA}\n"
    return [check(tmp_path, bad), check(tmp_path, good)]
