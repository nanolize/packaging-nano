"""Tests of the program tasks/check_frozen_revs.py that need no git remote.

Every configuration here is decided before the program asks a remote for a
tag: the file is missing, a revision is not a full commit hash, or a revision
has no ``frozen:`` comment.
"""

from __future__ import annotations

import runpy
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from collections.abc import Iterator

PROGRAM = Path(__file__).resolve().parents[3] / "tasks" / "check_frozen_revs.py"

SHA_A = "3e8a8703264a2f4a69428a0aa4dcb512790b2c8c"
SHA_B = "f368fb366ff7f2f808dd324b83a6d32267799e19"
HEADER = "Frozen rev validation failed:\n"


@pytest.fixture
def workdir() -> Iterator[Path]:
    with tempfile.TemporaryDirectory() as name:
        yield Path(name)


def run_program(args: list[str]) -> object:
    """Run the program as ``__main__`` and return what it exits with."""
    saved = sys.argv
    sys.argv = [str(PROGRAM), *args]
    try:
        runpy.run_path(str(PROGRAM), run_name="__main__")
    except SystemExit as exc:
        return exc.code
    finally:
        sys.argv = saved
    pytest.fail("the program returned without exiting")


def check(workdir: Path, text: str) -> object:
    config = workdir / ".pre-commit-config.yaml"
    config.write_text(text, encoding="utf-8", newline="\n")
    return run_program([str(config)])


def not_full_sha(repo: str, rev: str) -> str:
    return f"  - {repo}: rev '{rev}' is not a full 40-char SHA\n"


def test_missing_file_exits_2_and_prints_nothing(
    workdir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = run_program([str(workdir / "no-such-config.yaml")])
    captured = capsys.readouterr()
    assert code == 2
    assert captured.out == ""


def test_no_argument_is_a_usage_error(capsys: pytest.CaptureFixture[str]) -> None:
    code = run_program([])
    captured = capsys.readouterr()
    assert code == 2
    assert captured.out == ""
    assert captured.err != ""


def test_help_describes_the_program(capsys: pytest.CaptureFixture[str]) -> None:
    code = run_program(["--help"])
    captured = capsys.readouterr()
    assert code == 0
    assert "Validate frozen revs in pre-commit config files" in " ".join(
        captured.out.split()
    )
    assert "File to validate" in " ".join(captured.out.split())


def test_full_sha_without_frozen_comment_passes(
    workdir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = check(
        workdir,
        "repos:\n"
        "  - repo: https://example.invalid/hooks\n"
        f"    rev: {SHA_A}\n"
        "    hooks:\n"
        "      - id: check-toml\n",
    )
    assert code == 0
    assert capsys.readouterr().out == ""


def test_empty_repos_list_passes(
    workdir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert check(workdir, "repos: []\n") == 0
    assert capsys.readouterr().out == ""


def test_config_without_repos_key_passes(
    workdir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert check(workdir, "fail_fast: true\n") == 0
    assert capsys.readouterr().out == ""


def test_tag_as_rev_fails_with_exact_report(
    workdir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = check(
        workdir,
        "repos:\n"
        "  - repo: https://example.invalid/hooks\n"
        "    rev: v6.0.0\n"
        "    hooks:\n"
        "      - id: check-toml\n",
    )
    captured = capsys.readouterr()
    assert code == 1
    assert captured.out == HEADER + not_full_sha(
        "https://example.invalid/hooks", "v6.0.0"
    )


def test_tag_as_rev_fails_even_with_frozen_comment(
    workdir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # The hash check comes first: the frozen tag is never looked up.
    code = check(
        workdir,
        "repos:\n"
        "  - repo: https://example.invalid/hooks\n"
        "    rev: v6.0.0  # frozen: v6.0.0\n",
    )
    captured = capsys.readouterr()
    assert code == 1
    assert captured.out == HEADER + not_full_sha(
        "https://example.invalid/hooks", "v6.0.0"
    )


@pytest.mark.parametrize(
    "rev",
    [
        SHA_A[:39],  # one character short
        SHA_A + "0",  # one character long
        SHA_A[:7],  # abbreviated hash
        SHA_A.upper(),  # upper-case hexadecimal digits
        "g" + SHA_A[1:],  # 40 characters, one not hexadecimal
        "main",
    ],
    ids=["len39", "len41", "abbreviated", "uppercase", "non_hex", "branch"],
)
def test_rev_that_is_not_40_lowercase_hex_fails(
    workdir: Path, capsys: pytest.CaptureFixture[str], rev: str
) -> None:
    code = check(
        workdir,
        f"repos:\n  - repo: https://example.invalid/hooks\n    rev: {rev}\n",
    )
    captured = capsys.readouterr()
    assert code == 1
    assert captured.out == HEADER + not_full_sha("https://example.invalid/hooks", rev)


@pytest.mark.parametrize(
    "rev_line",
    [
        f"rev: {SHA_A}",
        f"rev: '{SHA_A}'",
        f'rev: "{SHA_A}"',
        f"rev: {SHA_A}  # pinned by hand",
        f"rev: {SHA_A}  # Frozen: v6.0.0",
        f"rev: {SHA_A}  # frozen v6.0.0",
    ],
    ids=["plain", "single_quoted", "double_quoted", "comment", "capital", "no_colon"],
)
def test_full_sha_that_is_not_frozen_passes(
    workdir: Path, capsys: pytest.CaptureFixture[str], rev_line: str
) -> None:
    # Only a comment that reads "frozen:" names a tag to compare with.
    code = check(
        workdir,
        f"repos:\n  - repo: https://example.invalid/hooks\n    {rev_line}\n",
    )
    assert code == 0
    assert capsys.readouterr().out == ""


def test_frozen_comment_on_another_key_is_not_a_frozen_rev(
    workdir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = check(
        workdir,
        "repos:\n"
        "  - repo: https://example.invalid/hooks  # frozen: v6.0.0\n"
        f"    rev: {SHA_A}\n"
        "    hooks:\n"
        "      - id: check-toml  # frozen: v6.0.0\n",
    )
    assert code == 0
    assert capsys.readouterr().out == ""


def test_entries_without_repo_or_rev_are_skipped(
    workdir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = check(
        workdir,
        "repos:\n"
        "  - repo: local\n"
        "    hooks:\n"
        "      - id: check-frozen-revs\n"
        "  - rev: not-a-sha\n"
        "    hooks:\n"
        "      - id: orphan\n"
        "  - repo: https://example.invalid/empty\n"
        "    rev: ''\n",
    )
    assert code == 0
    assert capsys.readouterr().out == ""


def test_every_failing_repo_is_reported_in_file_order(
    workdir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = check(
        workdir,
        "repos:\n"
        "  - repo: https://example.invalid/zeta\n"
        "    rev: v2\n"
        "  - repo: https://example.invalid/good\n"
        f"    rev: {SHA_B}\n"
        "  - repo: local\n"
        "    hooks:\n"
        "      - id: mine\n"
        "  - repo: https://example.invalid/alpha\n"
        f"    rev: {SHA_A[:12]}  # frozen: v1.0.0\n",
    )
    captured = capsys.readouterr()
    assert code == 1
    assert captured.out == (
        HEADER
        + not_full_sha("https://example.invalid/zeta", "v2")
        + not_full_sha("https://example.invalid/alpha", SHA_A[:12])
    )


def test_result_follows_the_file_across_repeated_runs(
    workdir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bad = "repos:\n  - repo: https://example.invalid/hooks\n    rev: v1\n"
    good = f"repos:\n  - repo: https://example.invalid/hooks\n    rev: {SHA_A}\n"
    report = HEADER + not_full_sha("https://example.invalid/hooks", "v1")

    assert check(workdir, bad) == 1
    assert capsys.readouterr().out == report
    # The same file again gives the same report, not an accumulated one.
    assert check(workdir, bad) == 1
    assert capsys.readouterr().out == report
    # Once the revision is fixed the earlier failure leaves no trace.
    assert check(workdir, good) == 0
    assert capsys.readouterr().out == ""
