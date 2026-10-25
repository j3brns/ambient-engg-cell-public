# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Deterministic runtime session identity and agent response contract."""

import hashlib
import json
from typing import Tuple


def build_invocation_session_id(session_id: str) -> str:
    """Pad a session id so AgentCore sees at least 33 characters.

    AgentCore rejects session ids shorter than 33 chars. Our internal
    ids can be any length (user-provided, UUID, etc.), so we add a
    deterministic suffix when needed.
    """
    if len(session_id) >= 33:
        return session_id
    padding = hashlib.sha256(session_id.encode("utf-8")).hexdigest()[: 32 - len(session_id)]
    return f"{session_id}-{padding}"


def decode_agent_response(raw: bytes) -> Tuple[str, str, bool]:
    """Parse an AgentCore reply into `(text, status, requires_human)`.

    The canonical agent-side contract is exactly one of:

    - `{"status": "completed",   "result": <text or dict>}`
    - `{"status": "interrupted", "question": <text>}`
    - `{"status": "error",       "error": <text>}`

    Anything else is treated as an error.
    """
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return raw.decode("utf-8", errors="replace"), "error", False

    if not isinstance(data, dict):
        return str(data), "error", False

    status = data.get("status")
    if status == "interrupted":
        question = (
            data.get("question") or data.get("human_input_question") or data.get("result") or ""
        )
        return str(question), "interrupted", True

    if status == "error":
        text = str(data.get("error") or data.get("result") or "Agent execution failed")
        return text, "error", False

    if status == "completed":
        result = data.get("result", "")
        if isinstance(result, dict):
            text = (
                result.get("response", "")
                or result.get("output", "")
                or result.get("text", "")
                or result.get("answer", "")
                or str(result)
            )
        else:
            text = str(result)
        return text, "completed", False

    return (
        str(data.get("result", "Agent returned invalid status")),
        "error",
        False,
    )
