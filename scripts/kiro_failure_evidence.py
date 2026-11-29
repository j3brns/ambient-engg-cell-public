"""Classify recorded Kiro V3 failures without running a process."""

import json
import re
from typing import Literal

FailureEvidence = Literal[
    "interrupted",
    "process_failed",
    "required_mcp_failed",
    "agent_or_mode_unavailable",
    "run_error",
    "invalid_stream",
    "missing_terminal_evidence",
]


_ERROR_IDENTIFIER = re.compile(r"[A-Za-z0-9_.:-]{1,128}")


def _valid_run_error(data: object) -> bool:
    if not isinstance(data, dict) or "sessionId" not in data:
        return False
    session_id = data["sessionId"]
    return (
        (session_id is None or isinstance(session_id, str))
        and isinstance(data.get("stage"), str)
        and isinstance(data.get("message"), str)
        and all(
            isinstance(data[field], str) and _ERROR_IDENTIFIER.fullmatch(data[field])
            for field in ("errorType", "retryErrorType")
            if field in data
        )
    )


def classify_failure_evidence(
    stdout: str, exit_code: int, *, interruption_confirmed: bool = False
) -> FailureEvidence:
    """Classify redacted stdout and the observed process outcome."""
    if interruption_confirmed:
        return "interrupted"
    if exit_code == 3:
        return "required_mcp_failed"
    if exit_code == 4:
        return "agent_or_mode_unavailable"
    if exit_code != 0:
        return "process_failed"
    if not stdout:
        return "missing_terminal_evidence"

    # shortcut: recognise documented failure events only until a pinned successful capture is available.
    lines = stdout.removesuffix("\n").split("\n")
    for index, line in enumerate(lines):
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            return "invalid_stream"
        if not isinstance(event, dict) or not isinstance(event.get("type"), str):
            return "invalid_stream"
        if event["type"] == "runError":
            terminal_error = index == len(lines) - 1 and _valid_run_error(event.get("data"))
            return "run_error" if terminal_error else "invalid_stream"
    return "missing_terminal_evidence"
