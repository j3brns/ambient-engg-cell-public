#!/usr/bin/env python3
"""Bound first-party module size; complexity remains a separate Ruff gate."""

from __future__ import annotations

import argparse
from pathlib import Path

ROOTS = ("src", "scripts", "tests", "checks", "infrastructure", "agent", "frontend/src")
LIMIT = 500
SUFFIXES = {".py", ".ts", ".tsx"}


def violations(root: Path) -> list[str]:
    errors = []
    for folder in ROOTS:
        for path in sorted((root / folder).rglob("*")):
            if path.is_file() and path.suffix in SUFFIXES:
                count = len(path.read_text(encoding="utf-8").splitlines())
                if count > LIMIT:
                    errors.append(f"{path.relative_to(root)}: {count} lines exceeds {LIMIT}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    errors = violations(args.root)
    for error in errors:
        print(error)
    return bool(errors)


if __name__ == "__main__":
    raise SystemExit(main())
