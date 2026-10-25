#!/usr/bin/env python3
"""Validate documentation in the staged index or an explicit CI commit range.

This enforces changed-document presence, required documents and local Markdown
links. It cannot judge prose accuracy: reviewers must verify semantic currency.
Unstaged documentation never satisfies a staged source change. Whitespace-only
edits do not satisfy the change requirement. Meaningless prose or timestamp
changes can still pass; no syntactic hook can establish semantic accuracy.
"""

from __future__ import annotations

import argparse
import posixpath
import re
import subprocess
import sys
from pathlib import PurePosixPath
from urllib.parse import unquote, urlsplit

REQUIRED = {
    "README.md",
    "docs/BRIEF.md",
    "docs/DESIGN.md",
    "docs/QUALITY.md",
    "docs/DEVELOPMENT.md",
}
GIT_TIMEOUT_SECONDS = 30

RULES = (
    (("src/", "frontend/src/"), {"docs/DESIGN.md"}),
    (("scripts/", "tests/", "checks/", ".pre-commit-config.yaml", "config/"), {"docs/QUALITY.md"}),
    (
        (
            "infrastructure/",
            "agent/",
            "frontend/package.json",
            "frontend/package-lock.json",
            "frontend/pnpm-lock.yaml",
            "frontend/tsconfig",
            "frontend/vite.config.",
            "frontend/eslint.config.",
            "frontend/Dockerfile",
            "pyproject.toml",
            "uv.lock",
            ".python-version",
            "Makefile",
            ".gitlab-ci.yml",
            ".gitlab/",
            ".github/",
            ".gitignore",
        ),
        {"docs/DEVELOPMENT.md"},
    ),
)


def git(*args: str, check: bool = True) -> bytes:
    return subprocess.run(
        ["git", *args], check=check, capture_output=True, timeout=GIT_TIMEOUT_SECONDS
    ).stdout


def normalise(data: bytes) -> bytes:
    return b" ".join(data.split())


def snapshot(revision: str | None) -> dict[str, bytes]:
    if revision is None:
        names = git("ls-files", "--stage", "-z").split(b"\0")
        result = {}
        for item in names:
            if not item:
                continue
            meta, name = item.split(b"\t", 1)
            mode, sha, stage = meta.split()
            if stage != b"0":
                raise ValueError("Resolve merge conflicts before validating documentation")
            result[name.decode()] = git("cat-file", "blob", sha.decode())
        return result
    result = {}
    for name in git("ls-tree", "-rz", "--name-only", revision).split(b"\0"):
        if name:
            result[name.decode()] = git("show", revision + ":" + name.decode())
    return result


def empty_or_revision(value: str | None) -> dict[str, bytes]:
    if not value or set(value) == {"0"}:
        return {}
    return snapshot(value)


def validate(before: dict[str, bytes], after: dict[str, bytes]) -> list[str]:
    errors = []
    missing = REQUIRED - after.keys()
    errors.extend(f"Required document missing: {p}" for p in sorted(missing))
    changed = {p for p in before.keys() | after.keys() if before.get(p) != after.get(p)}
    meaningful = {
        p for p in changed if p in after and normalise(after[p]) != normalise(before.get(p, b""))
    }
    for prefixes, documents in RULES:
        affected = sorted(p for p in changed if any(p.startswith(x) for x in prefixes))
        if affected and not (meaningful & documents):
            errors.append(
                f"Changes to {', '.join(affected)} require a substantive staged/committed update to {', '.join(sorted(documents))}"
            )
    for name, data in after.items():
        if not name.endswith(".md"):
            continue
        text = data.decode("utf-8")
        # Ignore fenced examples so sample links do not become requirements.
        text = re.sub(r"```.*?```|~~~.*?~~~", "", text, flags=re.S)
        targets = re.findall(r"!?\[[^\]]*\]\(([^)]+)\)", text)
        # Reference definitions cover full, collapsed and shortcut references.
        # Validate every link definition, including unused ones, to avoid stale
        # targets. Footnote definitions contain prose rather than link targets.
        targets.extend(re.findall(r"^ {0,3}\[(?!\^)[^\]]+\]:[ \t]*(<[^>]+>|\S+)", text, flags=re.M))
        for target in targets:
            target = target.strip().split(' "', 1)[0].strip("<>")
            url = urlsplit(target)
            if url.scheme or url.netloc or not url.path:
                continue
            resolved = posixpath.normpath(
                posixpath.join(str(PurePosixPath(name).parent), unquote(url.path))
            )
            if resolved.startswith("../") or resolved.startswith("/"):
                errors.append(f"{name}: link escapes repository: {target}")
            elif resolved not in after and not any(
                p.startswith(resolved.rstrip("/") + "/") for p in after
            ):
                errors.append(f"{name}: missing link target: {target}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", help="CI base commit (all-zero SHA means initial commit)")
    parser.add_argument("--head", help="CI head commit; requires --base")
    args = parser.parse_args()
    if (args.base is None) != (args.head is None):
        parser.error("--base and --head must be provided together")
    try:
        errors = []
        if args.head:
            initial = not args.base or set(args.base) == {"0"}
            selection = args.head if initial else args.base + ".." + args.head
            # The project owns its first-parent integration history. Imported or
            # merged second-parent commits may follow another documentation contract.
            # Validate every integration commit against its first parent instead.
            commits = (
                git("rev-list", "--first-parent", "--reverse", selection).decode().splitlines()
            )
            for commit in commits:
                lineage = git("rev-list", "--parents", "-n", "1", commit).decode().split()
                before = snapshot(lineage[1]) if len(lineage) > 1 else {}
                errors.extend(
                    f"{commit[:12]}: {error}" for error in validate(before, snapshot(commit))
                )
            if not commits:
                errors.extend(validate(snapshot(args.head), snapshot(args.head)))
        else:
            head = git("rev-parse", "--verify", "HEAD", check=False).decode().strip()
            errors = validate(empty_or_revision(head), snapshot(None))
    except (subprocess.SubprocessError, ValueError, UnicodeDecodeError) as exc:
        print(f"Documentation check failed: {exc}", file=sys.stderr)
        return 1
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print("Documentation contract passed (semantic accuracy still requires review).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
