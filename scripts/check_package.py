#!/usr/bin/env python3
"""Install the actual wheel outside the checkout and verify maintained source coverage."""

from __future__ import annotations

import argparse
import subprocess
import tempfile
import tomllib
import venv
import zipfile
from pathlib import Path


def check(wheel: Path, root: Path) -> None:
    expected = {
        path.relative_to(root / "src").as_posix()
        for path in (root / "src/ambient_cell").rglob("*.py")
    }
    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())
    missing = expected - names
    if missing:
        raise ValueError(f"Wheel omits maintained source: {sorted(missing)}")
    if not any(name.endswith("licenses/LICENSES/ambient-MIT-0.txt") for name in names):
        raise ValueError("Wheel omits upstream licence notice")
    with tempfile.TemporaryDirectory(prefix="ambient-wheel-") as directory:
        outside = Path(directory)
        venv.EnvBuilder(with_pip=True).create(outside / "venv")
        python = outside / "venv/bin/python"
        subprocess.run(
            [str(python), "-m", "pip", "install", "--no-index", "--no-deps", str(wheel)],
            cwd=outside,
            check=True,
            timeout=120,
            capture_output=True,
        )
        probe = """
import importlib, importlib.util, pathlib, pkgutil
import ambient_cell.domain as domain
for module in pkgutil.walk_packages(domain.__path__, domain.__name__ + '.'):
    importlib.import_module(module.name)
for name in ('ambient_cell.platform', 'ambient_cell.agent'):
    assert importlib.util.find_spec(name), name
assert 'site-packages' in str(pathlib.Path(domain.__file__).resolve())
print('Installed wheel: pure domain imports without AWS/framework dependencies')
"""
        subprocess.run([str(python), "-I", "-c", probe], cwd=outside, check=True, timeout=30)
    print(f"Wheel contains all {len(expected)} maintained Python modules and its licence")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path, nargs="?")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    project = tomllib.loads((root / "pyproject.toml").read_text())["project"]
    name = project["name"].replace("-", "_")
    wheel = args.wheel or root / "dist" / f"{name}-{project['version']}-py3-none-any.whl"
    check(wheel.resolve(), root)


if __name__ == "__main__":
    main()
