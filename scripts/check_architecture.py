#!/usr/bin/env python3
"""Check maintained package dependencies without importing AWS or agent frameworks."""

from __future__ import annotations

import ast
import sys
from pathlib import Path


def imports(path: Path, source: Path) -> set[str]:
    names = set()
    for node in ast.walk(ast.parse(path.read_text(), filename=str(path))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                package = path.relative_to(source).parts[:-1]
                base = package[: len(package) - node.level + 1]
                suffixes = [node.module] if node.module else [alias.name for alias in node.names]
                names.update(".".join((*base, suffix)) for suffix in suffixes)
            elif node.module:
                names.add(node.module)
    return names


def violations(root: Path) -> list[str]:
    errors = []
    package = root / "src/ambient_cell"
    for path in sorted(package.rglob("*.py")):
        relative = path.relative_to(package)
        for name in imports(path, root / "src"):
            top = name.split(".")[0]
            if relative.parts[0] == "domain" and top not in sys.stdlib_module_names:
                if not name.startswith("ambient_cell.domain"):
                    errors.append(f"{relative}: domain imports effect/framework dependency {name}")
            if relative.parts[0] == "platform" and (
                name.startswith("langchain") or top in {"langgraph", "bedrock_agentcore"}
            ):
                errors.append(f"{relative}: platform imports agent framework {name}")
            if relative.parts[0] == "platform" and name.startswith("ambient_cell.agent"):
                errors.append(f"{relative}: platform depends on agent implementation {name}")
            if relative.parts[0] == "agent" and name.startswith("ambient_cell.platform"):
                errors.append(f"{relative}: agent depends on platform implementation {name}")
    return errors


def main() -> int:
    errors = violations(Path(__file__).resolve().parent.parent)
    for error in errors:
        print(error)
    if not errors:
        print("Maintained domain/platform/agent dependencies checked")
    return bool(errors)


if __name__ == "__main__":
    raise SystemExit(main())
