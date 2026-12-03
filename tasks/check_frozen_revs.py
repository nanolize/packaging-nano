#!/usr/bin/env -S uv run --script

# /// script
# dependencies = ["ruamel.yaml"]
# ///

from __future__ import annotations

import argparse
import asyncio
import re
from pathlib import Path
from typing import Any

from ruamel.yaml import YAML  # type: ignore[import-not-found]

FULL_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
FROZEN_RE = re.compile(r"frozen:\s*(\S+)")


yaml = YAML(typ="rt")  # round-trip keeps the "# frozen: <tag>" comments


def extract_frozen_tag(repo_node: Any) -> str | None:
    token = "rev" in repo_node and repo_node.ca.items.get("rev")
    comment = token and token[2]
    m = comment and FROZEN_RE.search(comment.value)
    return m.group(1) if m else None


async def resolve_tag_via_git(repo: str, tag: str) -> str | None:
    proc = await asyncio.create_subprocess_exec(
        "git",
        "ls-remote",
        "--tags",
        repo,
        tag,
        f"{tag}^{{}}",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    stdout, _ = await proc.communicate()
    if proc.returncode != 0:
        return None
    refs = [line.split() for line in stdout.decode().splitlines() if line.strip()]
    # "^{}" is the commit an annotated tag points at; a lightweight tag has only itself.
    peeled = [sha for sha, ref in refs if ref.endswith("^{}")]
    return (peeled or [refs[0][0]])[0] if refs else None


async def validate_repo(repo_node: Any) -> list[str]:
    repo = repo_node.get("repo")
    rev = repo_node.get("rev")
    if not repo or not rev:
        return []
    if not FULL_SHA_RE.fullmatch(rev):
        return [f"{repo}: rev '{rev}' is not a full 40-char SHA"]
    tag = extract_frozen_tag(repo_node)
    if not tag:
        return []
    tag_sha = await resolve_tag_via_git(repo, tag)
    if tag_sha is None:
        return [f"{repo}: release tag {tag!r} not found on GitHub"]
    if tag_sha != rev:
        return [f"{repo}: tag {tag!r} resolves to {tag_sha}, expected {rev}"]
    return []


async def main_async(repos: Any) -> int:
    results = await asyncio.gather(*map(validate_repo, repos))
    errors = [err for group in results for err in group]
    if errors:
        print("Frozen rev validation failed:")
        for err in errors:
            print(f"  - {err}")
    return int(bool(errors))


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate frozen revs in pre-commit config files"
    )
    parser.add_argument(
        "file",
        type=Path,
        help="File to validate (path to .pre-commit-config.yaml)",
    )
    path = parser.parse_args().file
    if not path.exists():
        return 2
    return asyncio.run(main_async(yaml.load(path).get("repos", [])))


if __name__ == "__main__":
    raise SystemExit(main())
