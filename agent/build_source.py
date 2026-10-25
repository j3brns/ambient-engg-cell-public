# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Prepare AgentCore BYO source from the maintained package and root dependency extra."""

from __future__ import annotations

import argparse
import json
import shutil
import tomllib
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[1]


def build_source(repository: Path, output: Path, config_path: Path | None = None) -> Path:
    """Generate a clean source artifact; do not deploy or resolve AWS credentials."""
    repository = repository.resolve()
    output = output.resolve()
    config_path = (config_path or repository / "agent/config.yaml").resolve()
    with (repository / "pyproject.toml").open("rb") as stream:
        root = tomllib.load(stream)
    dependencies = root["project"]["optional-dependencies"]["agent"]
    if not config_path.is_file():
        raise FileNotFoundError(f"Agent configuration does not exist: {config_path}")
    if output == repository or output in repository.parents:
        raise ValueError("Output must not replace the repository or its parent")
    package = repository / "src/ambient_cell/agent"
    if output == package or package in output.parents:
        raise ValueError("Output must not replace or nest inside the maintained package")
    if output.exists():
        raise FileExistsError(f"Output already exists; select a new clean artifact path: {output}")
    output.mkdir(parents=True)
    try:
        target_package = output / "src/ambient_cell"
        target_package.mkdir(parents=True)
        shutil.copy2(repository / "src/ambient_cell/__init__.py", target_package / "__init__.py")
        shutil.copytree(
            package, target_package / "agent", ignore=shutil.ignore_patterns("__pycache__")
        )
        (output / "LICENSES").mkdir()
        shutil.copy2(
            repository / "LICENSES/ambient-MIT-0.txt",
            output / "LICENSES/ambient-MIT-0.txt",
        )
        (output / "agent").mkdir()
        shutil.copy2(config_path, output / "agent/config.yaml")
        shutil.copy2(repository / "agent/entrypoint.py", output / "app.py")
        # This manifest is generated build output, never a second dependency authority.
        document = [
            "# Generated from the repository root pyproject.toml; do not edit.",
            "[build-system]",
            f"requires = {json.dumps(root['build-system']['requires'])}",
            f"build-backend = {json.dumps(root['build-system']['build-backend'])}",
            "",
            "[project]",
            f"name = {json.dumps(root['project']['name'])}",
            f"version = {json.dumps(root['project']['version'])}",
            f"requires-python = {json.dumps(root['project']['requires-python'])}",
            f"dependencies = {json.dumps(dependencies)}",
            'license-files = ["LICENSES/*"]',
            "",
            "[tool.setuptools.packages.find]",
            'where = ["src"]',
            "",
        ]
        (output / "pyproject.toml").write_text("\n".join(document), encoding="utf-8")
    except Exception:
        shutil.rmtree(output)
        raise
    return output


def main() -> None:
    """Build a local source directory for the deployment CLI's BYO codeLocation."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--config", type=Path)
    args = parser.parse_args()
    print(build_source(REPOSITORY, args.output, args.config))


if __name__ == "__main__":
    main()
