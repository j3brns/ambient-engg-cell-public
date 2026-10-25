# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Import order must not require an already-initialized agent or checkout path."""

import os
import subprocess
import sys

import pytest


@pytest.mark.parametrize(
    "modules",
    [
        ["ambient_cell.agent.tools.text_inspection", "ambient_cell.agent.core.agent_core"],
        ["ambient_cell.agent.core.agent_core", "ambient_cell.agent.tools.text_inspection"],
    ],
)
def test_agent_and_tools_import_in_fresh_process_without_sdk_calls(tmp_path, modules):
    script = f"""
import importlib
from unittest.mock import patch
with patch("boto3.client", side_effect=AssertionError("No AWS client during imports")), \\
     patch("boto3.resource", side_effect=AssertionError("No AWS resource during imports")):
    loaded = [importlib.import_module(name) for name in {modules!r}]
    from ambient_cell.agent.tools.text_inspection import create_text_inspection_tool_func
    assert '"characters": 5' in create_text_inspection_tool_func()("hello")
    print("Imported independently:", [module.__file__ for module in loaded])
"""
    environment = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
    environment["AWS_EC2_METADATA_DISABLED"] = "true"
    result = subprocess.run(
        [sys.executable, "-I", "-c", script],
        cwd=tmp_path,
        env=environment,
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Imported independently:" in result.stdout
