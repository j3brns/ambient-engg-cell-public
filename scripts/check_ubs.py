#!/usr/bin/env python3
"""Run pinned UBS and verify scan completeness; findings require human disposition.

No upstream installer, hooks or automatic update runs. This gate checks execution
and inventory, not zero heuristic findings. Reports remain under dist/quality.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def command(args: list[str], cwd: Path, timeout: int = 120) -> str:
    return subprocess.run(
        args, cwd=cwd, text=True, capture_output=True, check=True, timeout=timeout
    ).stdout.strip()


def unique_pairs(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def scan_counts(scanner: dict) -> dict:
    if not isinstance(scanner, dict):
        raise ValueError("UBS scanner summary must be an object")
    if scanner.get("language") != "python" or scanner.get("error") or scanner.get("module_error"):
        raise ValueError("UBS Python scanner failed or was not selected")
    if scanner.get("status") not in (None, "ok"):
        raise ValueError("UBS Python scanner was incomplete")
    totals = {key: scanner.get(key) for key in ("files", "critical", "warning", "info")}
    if any(type(value) is not int or value < 0 for value in totals.values()):
        raise ValueError("UBS counts must be nonnegative integers")
    return totals


def validate_scan(report: dict, expected: int, returncode: int) -> None:
    if expected <= 0:
        raise ValueError("UBS source inventory is empty")
    if returncode not in (0, 1) or report.get("error") or report.get("failed_modules"):
        raise ValueError("UBS execution failed or was incomplete")
    if report.get("status") not in (None, "ok"):
        raise ValueError("UBS did not report successful execution")
    scanners = report.get("scanners")
    if not isinstance(scanners, list) or len(scanners) != 1:
        raise ValueError("UBS must report exactly the selected Python scanner")
    totals = scan_counts(scanners[0])
    if (
        totals["files"] != expected
        or report.get("totals") != totals
        or any(type(value) is not int for value in report.get("totals", {}).values())
    ):
        raise ValueError("UBS inventory or totals do not match selected source")
    if returncode == 1 and not (totals["critical"] or totals["warning"]):
        raise ValueError("UBS failed without reporting findings")


def checkout(config: dict, location: Path, root: Path) -> None:
    if not location.exists():
        location.parent.mkdir(parents=True, exist_ok=True)
        command(
            [
                "git",
                "clone",
                "--quiet",
                "--depth",
                "1",
                "--branch",
                config["tag"],
                config["repository"],
                str(location),
            ],
            root,
            300,
        )
    if command(["git", "rev-parse", "HEAD"], location) != config["revision"]:
        raise ValueError("UBS source does not match pinned revision")
    if command(["git", "status", "--porcelain", "--untracked-files=all"], location):
        raise ValueError("UBS source has local modifications")
    if not (location / "ubs").is_file():
        raise ValueError("Pinned UBS executable is absent")


def prerequisites(config: dict, root: Path) -> None:
    if sys.platform != "linux":
        raise ValueError("UBS gate requires Linux or WSL")
    for tool in ("bash", "git", "jq", "rg", "timeout", "ast-grep"):
        if shutil.which(tool) is None:
            raise ValueError(f"Missing UBS prerequisite: {tool}")
    if shutil.which("ubs-python"):
        raise ValueError("ubs-python on PATH would override the pinned scanner")
    expected = "ast-grep " + config["ast_grep_version"]
    if command(["ast-grep", "--version"], root) != expected:
        raise ValueError(f"Expected {expected}")


def environment() -> dict[str, str]:
    return {
        "PATH": os.environ["PATH"],
        "HOME": str(Path.home()),
        "LANG": "C.UTF-8",
        "ENABLE_UV_TOOLS": "0",
        "UBS_NO_AUTO_UPDATE": "1",
        "UBS_ALLOW_NO_SCAN": "0",
    }


def selected_files(root: Path, config: dict) -> list[Path]:
    paths = sorted({p for folder in config["roots"] for p in (root / folder).rglob("*.py")})
    if not paths:
        raise ValueError("UBS source inventory is empty")
    if any(p.is_symlink() for p in paths):
        raise ValueError("UBS source inventory cannot include symbolic links")
    return paths


def scan(root: Path, source: Path) -> dict:
    config = json.loads((root / "config/ubs.json").read_text(), object_pairs_hook=unique_pairs)
    output = root / "dist/quality"
    output.mkdir(parents=True, exist_ok=True)
    for name in ("ubs.json", "source.json"):
        (output / name).write_text('{"error":"not_completed"}\n')
    (output / "ubs.log").write_text("Scan started; completion not established.\n")
    prerequisites(config, root)
    checkout(config, source, root)
    paths = selected_files(root, config)
    with tempfile.TemporaryDirectory(prefix="ambient-ubs-") as directory:
        inventory = {}
        for path in paths:
            target = Path(directory) / path.relative_to(root)
            target.parent.mkdir(parents=True, exist_ok=True)
            data = path.read_bytes()
            target.write_bytes(data)
            inventory[path.relative_to(root).as_posix()] = hashlib.sha256(data).hexdigest()
        result = subprocess.run(
            [
                "bash",
                str(source / "ubs"),
                "--ci",
                "--no-auto-update",
                "--only=python",
                "--format=json",
                "--fail-on-warning",
                directory,
            ],
            cwd=root,
            env=environment(),
            text=True,
            capture_output=True,
            check=False,
            timeout=config["timeout_seconds"],
        )
    (output / "ubs.json").write_text(result.stdout)
    (output / "ubs.log").write_text(result.stderr)
    (output / "source.json").write_text(
        json.dumps(
            {
                "ubs_revision": config["revision"],
                "exit_code": result.returncode,
                "file_sha256": inventory,
                "scope": config["roots"],
                "scope_note": (
                    "All recursively discovered .py files in configured roots: "
                    + ", ".join(config["roots"])
                    + "; tests/checks and frontend JavaScript/TypeScript are outside this Python scan. "
                    "Optional analyzers are disabled; findings require review, not a clean-code claim."
                ),
            },
            indent=2,
        )
        + "\n"
    )
    report = json.loads(result.stdout, object_pairs_hook=unique_pairs)
    if not isinstance(report, dict):
        raise ValueError("UBS report must be an object")
    validate_scan(report, len(paths), result.returncode)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument(
        "--source", type=Path, help="Pinned source checkout; otherwise use user cache"
    )
    args = parser.parse_args()
    root = args.root.resolve()
    source = args.source or Path.home() / ".cache/ambient-cell/ubs-0af10c926d6f"
    try:
        report = scan(root, source.resolve())
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"UBS gate failed: {exc}", file=sys.stderr)
        return 1
    print(
        f"UBS completed: {report['totals']}; review dist/quality/ubs.json, not a clean-code claim."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
