#!/usr/bin/env python3
"""Enforce branch coverage for the newly owned decision and job-execution core."""

from __future__ import annotations

import json
from pathlib import Path


def check(report: dict, minimum: float = 85) -> float:
    selected = {}
    for name, item in report["files"].items():
        name = "/" + name.replace("\\", "/")
        if "/ambient_cell/domain/" in name or name.endswith(
            "/ambient_cell/platform/job_execution/worker.py"
        ):
            selected[name] = item["summary"]
    if not any("/domain/" in name for name in selected) or not any(
        name.endswith("/job_execution/worker.py") for name in selected
    ):
        raise ValueError("Coverage omits the domain or job worker")
    for item in selected.values():
        if any(
            type(item[key]) is not int or item[key] < 0
            for key in ("num_branches", "covered_branches")
        ):
            raise ValueError("Coverage branch counts must be nonnegative integers")
        if item["covered_branches"] > item["num_branches"]:
            raise ValueError("Coverage branch counts are inconsistent")
    total = sum(item["num_branches"] for item in selected.values())
    covered = sum(item["covered_branches"] for item in selected.values())
    if total <= 0 or not 0 <= covered <= total:
        raise ValueError("Coverage has no valid branch inventory")
    percent = 100 * covered / total
    if percent < minimum:
        raise ValueError(f"Core branch coverage {percent:.2f}% is below {minimum}%")
    return percent


def main() -> None:
    path = Path("dist/verification/runtime-coverage.json")
    try:
        report = json.loads(path.read_text())
        percent = check(report)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise SystemExit(f"Coverage check failed: {exc}") from exc
    print(f"Core domain/job-worker branch coverage: {percent:.2f}% (minimum 85%)")


if __name__ == "__main__":
    main()
