# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Request identity and validation for durable known-result recovery."""

import hashlib
import json
import math
from typing import Any


def request_identity(job: dict, human_response: str | None) -> str:
    return hashlib.sha256(
        json.dumps(
            [job["jobId"], job["agentId"], job["sessionId"], job["prompt"], human_response],
            ensure_ascii=False,
        ).encode()
    ).hexdigest()


def read_checkpoint_result(checkpoint: Any, identity: str):
    """Validate a stored result before ownership or persistence decisions."""
    if (
        not isinstance(checkpoint, dict)
        or checkpoint.get("identity") != identity
        or checkpoint.get("status") not in {"completed", "interrupted", "error"}
        or not isinstance(checkpoint.get("text"), str)
        or not isinstance(checkpoint.get("requiresHuman"), bool)
        or not isinstance(checkpoint.get("conversationSaved"), bool)
    ):
        raise ValueError("Invalid execution checkpoint; manual reconciliation required")
    result_text = checkpoint["text"]
    agent_status = checkpoint["status"]
    requires_human_input = checkpoint["requiresHuman"]
    execution_time = float(checkpoint["executionTime"])
    if not math.isfinite(execution_time) or execution_time < 0:
        raise ValueError("Invalid checkpoint execution time")
    if requires_human_input != (agent_status == "interrupted"):
        raise ValueError("Invalid checkpoint human-input status")
    return result_text, agent_status, requires_human_input, execution_time
