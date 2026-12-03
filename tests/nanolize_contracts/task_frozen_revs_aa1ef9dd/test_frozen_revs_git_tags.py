"""Tests of how tasks/check_frozen_revs.py compares a rev with its frozen tag.

The program asks ``git ls-remote`` for the tag named in a ``frozen:`` comment.
No network is used here: ``repo`` is the path of a small bare repository that
each test writes into a temporary directory, object by object, so the program
resolves its tags with the ``git`` executable it needs anyway.
"""

from __future__ import annotations

import hashlib
import runpy
import sys
import tempfile
import zlib
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

import pytest

if TYPE_CHECKING:
    from collections.abc import Iterator

PROGRAM = Path(__file__).resolve().parents[3] / "tasks" / "check_frozen_revs.py"

IDENT = b"Tester <tester@example.invalid> 1700000000 +0000"
OTHER_SHA = "0123456789abcdef0123456789abcdef01234567"
HEADER = "Frozen rev validation failed:\n"


class Remote(NamedTuple):
    path: Path  # the bare repository, used as the ``repo`` of a config
    first: str  # commit that the tags v1.0.0 and v2.0.0 stand for
    second: str  # commit that the tag v3.0.0 stands for
    annotated: str  # the tag object of the annotated tag v2.0.0


def write_object(root: Path, kind: bytes, body: bytes) -> str:
    data = kind + b" " + str(len(body)).encode("ascii") + b"\x00" + body
    sha = hashlib.sha1(data, usedforsecurity=False).hexdigest()
    target = root / "objects" / sha[:2] / sha[2:]
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(zlib.compress(data))
    return sha


def write_commit(root: Path, tree: str, message: bytes) -> str:
    body = (
        b"tree " + tree.encode("ascii") + b"\n"
        b"author " + IDENT + b"\n"
        b"committer " + IDENT + b"\n\n" + message + b"\n"
    )
    return write_object(root, b"commit", body)


def write_ref(root: Path, name: str, sha: str) -> None:
    ref = root / name
    ref.parent.mkdir(parents=True, exist_ok=True)
    ref.write_text(sha + "\n", encoding="ascii", newline="\n")


@pytest.fixture
def remote() -> Iterator[Remote]:
    with tempfile.TemporaryDirectory() as name:
        root = Path(name) / "hooks.git"
        (root / "objects").mkdir(parents=True)
        (root / "refs" / "heads").mkdir(parents=True)
        (root / "HEAD").write_text(
            "ref: refs/heads/main\n", encoding="ascii", newline="\n"
        )
        (root / "config").write_text(
            "[core]\n\trepositoryformatversion = 0\n\tbare = true\n",
            encoding="ascii",
            newline="\n",
        )
        tree = write_object(root, b"tree", b"")
        first = write_commit(root, tree, b"first")
        second = write_commit(root, tree, b"second")
        annotated = write_object(
            root,
            b"tag",
            b"object " + first.encode("ascii") + b"\n"
            b"type commit\n"
            b"tag v2.0.0\n"
            b"tagger " + IDENT + b"\n\nrelease\n",
        )
        write_ref(root, "refs/heads/main", second)
        write_ref(root, "refs/tags/v1.0.0", first)  # lightweight tag
        write_ref(root, "refs/tags/v2.0.0", annotated)  # annotated tag
        write_ref(root, "refs/tags/v3.0.0", second)  # lightweight tag
        # A mismatch below is only one between distinct hashes.
        assert len({first, second, annotated, OTHER_SHA}) == 4
        yield Remote(root, first, second, annotated)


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


def check(remote: Remote, entries: list[tuple[str, str]]) -> object:
    """Check a config whose repos are (repo, text after ``rev:``) pairs."""
    lines = ["repos:"]
    for repo, rev in entries:
        lines += [f"  - repo: {repo}", f"    rev: {rev}", "    hooks:", "      - id: x"]
    config = remote.path.parent / ".pre-commit-config.yaml"
    config.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return run_program([str(config)])


def test_lightweight_tag_matching_rev_passes(
    remote: Remote, capsys: pytest.CaptureFixture[str]
) -> None:
    code = check(remote, [(str(remote.path), f"{remote.first}  # frozen: v1.0.0")])
    assert code == 0
    assert capsys.readouterr().out == ""


def test_lightweight_tag_of_another_commit_fails(
    remote: Remote, capsys: pytest.CaptureFixture[str]
) -> None:
    code = check(remote, [(str(remote.path), f"{remote.second}  # frozen: v1.0.0")])
    assert code == 1
    assert capsys.readouterr().out == (
        f"{HEADER}  - {remote.path}: tag 'v1.0.0' resolves to {remote.first},"
        f" expected {remote.second}\n"
    )


def test_annotated_tag_is_resolved_to_its_commit(
    remote: Remote, capsys: pytest.CaptureFixture[str]
) -> None:
    code = check(remote, [(str(remote.path), f"{remote.first}  # frozen: v2.0.0")])
    assert code == 0
    assert capsys.readouterr().out == ""


def test_hash_of_the_annotated_tag_object_is_not_the_frozen_rev(
    remote: Remote, capsys: pytest.CaptureFixture[str]
) -> None:
    code = check(remote, [(str(remote.path), f"{remote.annotated}  # frozen: v2.0.0")])
    assert code == 1
    assert capsys.readouterr().out == (
        f"{HEADER}  - {remote.path}: tag 'v2.0.0' resolves to {remote.first},"
        f" expected {remote.annotated}\n"
    )


def test_unknown_tag_is_reported_as_not_found(
    remote: Remote, capsys: pytest.CaptureFixture[str]
) -> None:
    code = check(remote, [(str(remote.path), f"{remote.first}  # frozen: v9.9.9")])
    assert code == 1
    assert capsys.readouterr().out == (
        f"{HEADER}  - {remote.path}: release tag 'v9.9.9' not found on GitHub\n"
    )


def test_branch_name_is_not_a_tag(
    remote: Remote, capsys: pytest.CaptureFixture[str]
) -> None:
    code = check(remote, [(str(remote.path), f"{remote.second}  # frozen: main")])
    assert code == 1
    assert capsys.readouterr().out == (
        f"{HEADER}  - {remote.path}: release tag 'main' not found on GitHub\n"
    )


def test_repository_that_cannot_be_read_is_reported_as_not_found(
    remote: Remote, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = remote.path.parent / "absent.git"
    code = check(remote, [(str(missing), f"{remote.first}  # frozen: v1.0.0")])
    assert code == 1
    assert capsys.readouterr().out == (
        f"{HEADER}  - {missing}: release tag 'v1.0.0' not found on GitHub\n"
    )


@pytest.mark.parametrize(
    "comment",
    [
        "# frozen: v3.0.0",
        "# frozen:v3.0.0",
        "# frozen:    v3.0.0",
        "# frozen: v3.0.0 (released last week)",
        "# was frozen: v3.0.0",
    ],
    ids=["plain", "no_space", "wide_space", "trailing_words", "leading_words"],
)
def test_tag_is_the_first_word_after_frozen_colon(
    remote: Remote, capsys: pytest.CaptureFixture[str], comment: str
) -> None:
    repo = str(remote.path)
    # v3.0.0 is the second commit: that rev passes and the first one fails.
    assert check(remote, [(repo, f"{remote.second}  {comment}")]) == 0
    assert capsys.readouterr().out == ""
    assert check(remote, [(repo, f"{remote.first}  {comment}")]) == 1
    assert capsys.readouterr().out == (
        f"{HEADER}  - {repo}: tag 'v3.0.0' resolves to {remote.second},"
        f" expected {remote.first}\n"
    )


def test_all_kinds_of_failure_are_listed_in_file_order(
    remote: Remote, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = str(remote.path)
    code = check(
        remote,
        [
            (repo, f"{OTHER_SHA}  # frozen: v3.0.0"),
            (repo, f"{remote.first}  # frozen: v1.0.0"),
            (repo, "v1.0.0  # frozen: v1.0.0"),
            (repo, f"{OTHER_SHA}"),
            (repo, f"{remote.second}  # frozen: v0.0.1"),
            (repo, f"{remote.second}  # frozen: v2.0.0"),
        ],
    )
    assert code == 1
    assert capsys.readouterr().out == (
        f"{HEADER}"
        f"  - {repo}: tag 'v3.0.0' resolves to {remote.second},"
        f" expected {OTHER_SHA}\n"
        f"  - {repo}: rev 'v1.0.0' is not a full 40-char SHA\n"
        f"  - {repo}: release tag 'v0.0.1' not found on GitHub\n"
        f"  - {repo}: tag 'v2.0.0' resolves to {remote.first},"
        f" expected {remote.second}\n"
    )


def test_moving_a_tag_changes_the_next_result(
    remote: Remote, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = str(remote.path)
    entries = [(repo, f"{remote.first}  # frozen: v1.0.0")]
    assert check(remote, entries) == 0
    assert capsys.readouterr().out == ""
    # The tag is looked up on every run: once it moves, the same file fails.
    write_ref(remote.path, "refs/tags/v1.0.0", remote.second)
    assert check(remote, entries) == 1
    assert capsys.readouterr().out == (
        f"{HEADER}  - {repo}: tag 'v1.0.0' resolves to {remote.second},"
        f" expected {remote.first}\n"
    )
    # And once it moves back, the file passes again.
    write_ref(remote.path, "refs/tags/v1.0.0", remote.first)
    assert check(remote, entries) == 0
    assert capsys.readouterr().out == ""
