#!/usr/bin/env python3
"""Compare every imported upstream blob/mode with the pinned source tree."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

PIN = "7b9e0f1b7d45ac4c704e6f40090d029323e43c79"
PREFIX = "upstream/ambient"


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args], timeout=120)


def inventory(ref: str) -> dict[str, dict[str, str]]:
    result = {}
    for entry in git("ls-tree", "-rz", ref).split(b"\0"):
        if entry:
            meta, path = entry.split(b"\t", 1)
            mode, kind, sha = meta.decode().split()
            if kind != "blob":
                raise ValueError(f"Unexpected upstream object type: {kind}")
            result[path.decode()] = {"mode": mode, "blob_sha": sha}
    return result


def receipt_commit(path: Path, *, generating: bool) -> str:
    """Read an immutable baseline, permitting HEAD only for explicit first generation."""
    try:
        content = path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        if generating:
            return "HEAD"
        raise ValueError(f"{path}: receipt is missing; use --write only to generate it") from exc
    except (OSError, UnicodeError) as exc:
        raise ValueError(f"{path}: cannot read receipt: {exc}") from exc
    try:
        receipt = json.loads(content)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path}: invalid JSON at line {exc.lineno}, column {exc.colno}") from exc
    if not isinstance(receipt, dict):
        raise ValueError(f"{path}: receipt must be a JSON object")
    revision = receipt.get("import_commit")
    if not isinstance(revision, str) or re.fullmatch(r"[0-9a-fA-F]{40}", revision) is None:
        raise ValueError(f"{path}: import_commit must be a full 40-character commit SHA")
    return revision


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", type=Path)
    args = parser.parse_args()
    receipt_path = Path("docs/evidence/ambient-import.json")
    try:
        baseline = receipt_commit(receipt_path, generating=args.write is not None)
    except ValueError as exc:
        parser.error(str(exc))
    try:
        git("rev-parse", "--verify", f"{baseline}^{{commit}}")
    except subprocess.CalledProcessError:
        parser.error(f"{receipt_path}: import_commit {baseline!r} is not an available commit")
    source = inventory(PIN)
    imported = inventory(f"{baseline}:{PREFIX}")
    if not source or source != imported:
        raise ValueError("Imported source differs from pinned upstream tree")
    git("merge-base", "--is-ancestor", PIN, "HEAD")
    manifest = {
        "source": "https://github.com/aws-samples/sample-ambient-agent",
        "source_sha": PIN,
        "prefix": PREFIX,
        "import_commit": git("rev-parse", baseline).decode().strip(),
        "source_tree": git("rev-parse", f"{PIN}^{{tree}}").decode().strip(),
        "files": source,
        "licence_sha256": hashlib.sha256(git("show", f"{baseline}:{PREFIX}/LICENSE")).hexdigest(),
        "claim": "Exact source blobs/modes and reachable source history; no runtime verification",
    }
    notice = Path("LICENSES/ambient-MIT-0.txt").read_bytes()
    if hashlib.sha256(notice).hexdigest() != manifest["licence_sha256"]:
        raise ValueError("Maintained upstream licence notice differs from original")
    if args.write:
        args.write.parent.mkdir(parents=True, exist_ok=True)
        args.write.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    print(f"Verified {len(source)} original upstream files, modes and history at {PIN}")
    print("Original import remains immutable; maintained runtime layout is recorded in UPSTREAM.md")


if __name__ == "__main__":
    main()
