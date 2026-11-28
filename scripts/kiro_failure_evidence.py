"""Classify recorded Kiro V3 failures without running a process."""

import json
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
    for line in stdout.removesuffix("\n").split("\n"):
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            return "invalid_stream"
        if not isinstance(event, dict) or not isinstance(event.get("type"), str):
            return "invalid_stream"
        if event["type"] == "runError":
            return "run_error"
    return "missing_terminal_evidence"
