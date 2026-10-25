#!/usr/bin/env python3
"""Compare every imported upstream blob/mode with the pinned source tree."""

from __future__ import annotations

import argparse
import hashlib
import json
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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", type=Path)
    args = parser.parse_args()
    source = inventory(PIN)
    receipt_path = Path("docs/evidence/ambient-import.json")
    baseline = (
        json.loads(receipt_path.read_text())["import_commit"] if receipt_path.exists() else "HEAD"
    )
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
        "licence_sha256": hashlib.sha256(Path(PREFIX, "LICENSE").read_bytes()).hexdigest(),
        "claim": "Exact source blobs/modes and reachable source history; no runtime verification",
    }
    if args.write:
        args.write.parent.mkdir(parents=True, exist_ok=True)
        args.write.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    print(f"Verified {len(source)} original upstream files, modes and history at {PIN}")
    current = inventory(f"HEAD:{PREFIX}")
    changed = sorted(
        path for path in source.keys() | current.keys() if source.get(path) != current.get(path)
    )
    print(
        f"Committed HEAD derived tree differs in {len(changed)} files; original import remains immutable"
    )


if __name__ == "__main__":
    main()
