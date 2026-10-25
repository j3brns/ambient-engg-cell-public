"""Package maintained Lambda sources without local interpreter/build artifacts."""

from pathlib import Path

from aws_cdk import IgnoreMode
from aws_cdk import aws_lambda as lambda_

from .paths import SOURCE_ROOT

# CDK's GLOB matcher handles both root and nested generated paths. Keep the
# complete source tree: qualified handlers depend on platform/domain packages.
LAMBDA_SOURCE_EXCLUDES = [
    "**/__pycache__",
    "**/__pycache__/**",
    "**/*.pyc",
    "**/*.pyo",
    "**/*.egg-info",
    "**/*.egg-info/**",
]


def lambda_source_code(source_root: Path = SOURCE_ROOT) -> lambda_.Code:
    """Use CDK asset staging directly, with one shared source-only ignore policy."""
    return lambda_.Code.from_asset(
        str(source_root), exclude=LAMBDA_SOURCE_EXCLUDES, ignore_mode=IgnoreMode.GLOB
    )
