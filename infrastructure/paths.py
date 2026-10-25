"""Repository-owned deployment inputs, independent of the invoking directory."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SOURCE_ROOT = PROJECT_ROOT / "src"
FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"
CONFIG_PATH = Path(__file__).resolve().parent / "config.yml"
