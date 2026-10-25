#!/usr/bin/env python3
"""Cold-import the installed Lambda/agent entrypoints outside the source checkout."""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def handlers(root: Path) -> list[str]:
    result = {"ambient_cell.platform.frontend_config_handler.handler"}
    for path in (root / "infrastructure").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.keyword) and node.arg == "handler":
                if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                    result.add(node.value.value)
    if len(result) != 10 or any(not name.startswith("ambient_cell.platform.") for name in result):
        raise ValueError(f"Unexpected deployment entrypoints: {sorted(result)}")
    return sorted(result)


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    entrypoints = handlers(root)
    env = {key: value for key, value in os.environ.items() if not key.startswith("AWS_")}
    env.update(
        AWS_ACCESS_KEY_ID="test",
        AWS_SECRET_ACCESS_KEY="test",
        AWS_DEFAULT_REGION="us-east-1",
        AWS_REGION="us-east-1",
        AWS_EC2_METADATA_DISABLED="true",
        AWS_CONFIG_FILE="/dev/null",
        AWS_SHARED_CREDENTIALS_FILE="/dev/null",
        AWS_ENDPOINT_URL="http://127.0.0.1:9",
        REGION="us-east-1",
        OTEL_SDK_DISABLED="true",
        JOB_EXECUTION_QUEUE_URL="",
        CHAT_EXECUTION_FUNCTION_NAME="offline-chat",
        ALLOWED_ORIGIN="http://localhost",
    )
    for name in (
        "TASK_REGISTRY_TABLE",
        "AGENT_REGISTRY_TABLE",
        "CONVERSATION_STORE_TABLE",
        "CHAT_THREADS_TABLE",
        "AMBIENT_SIGNALS_TABLE",
        "IDEMPOTENCY_TABLE",
    ):
        env[name] = "offline-" + name.lower().replace("_", "-")
    probe = """
import importlib, json, sys
from pathlib import Path
from botocore.httpsession import URLLib3Session
def forbidden(*args, **kwargs):
    raise AssertionError('SDK network request during cold import')
URLLib3Session.send = forbidden
for module in ('text_inspection', 'human_input', 's3_reader'):
    importlib.import_module('ambient_cell.agent.tools.' + module)
for name in json.loads(sys.argv[1]):
    module, attribute = name.rsplit('.', 1)
    loaded = importlib.import_module(module)
    assert callable(getattr(loaded, attribute)), name
    assert 'site-packages' in str(Path(loaded.__file__).resolve()), loaded.__file__
agent = importlib.import_module('ambient_cell.agent.__main__')
assert callable(agent.main)
assert 'site-packages' in str(Path(agent.__file__).resolve())
print('Installed Lambda and agent entrypoints cold-imported with SDK network denied')
"""
    with tempfile.TemporaryDirectory(prefix="ambient-entrypoints-") as directory:
        subprocess.run(
            [sys.executable, "-I", "-c", probe, json.dumps(entrypoints)],
            cwd=directory,
            env=env,
            check=True,
            timeout=60,
        )


if __name__ == "__main__":
    main()
