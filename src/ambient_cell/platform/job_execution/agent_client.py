# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""
AgentCore Runtime wrapper.

Centralises the one call into `bedrock-agentcore:InvokeAgentRuntime` and
the parsing of its response envelope. Keeping this in its own module
owns transport stream consumption. Pure response policy lives in the domain.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict, Tuple

from ambient_cell.domain.agent_response import build_invocation_session_id, decode_agent_response
from ambient_cell.platform.job_execution.clients import agentcore_client_for_arn


def invoke_agent(
    agent_arn: str,
    session_id: str,
    prompt: str,
    job_id: str,
    *,
    client_factory=agentcore_client_for_arn,
) -> Dict[str, Any]:
    """Invoke AgentCore Runtime for one agent turn; return raw response."""
    invocation_session = build_invocation_session_id(session_id)
    payload = json.dumps(
        {
            "prompt": prompt,
            "session_id": invocation_session,
            "job_id": job_id,
            "metadata": {
                "timestamp": datetime.utcnow().isoformat(),
                "source": "multi-agent-platform",
            },
        }
    )
    client = client_factory(agent_arn)
    return client.invoke_agent_runtime(
        agentRuntimeArn=agent_arn,
        runtimeSessionId=invocation_session,
        payload=payload,
        qualifier="DEFAULT",
    )


def read_agent_response(
    response: Dict[str, Any], *, include_surface: bool = False
) -> Tuple[str, str, bool] | Tuple[str, str, bool, str]:
    """Consume the transport stream and decode its business response."""
    if "response" not in response:
        return "", "error", False
    raw = response["response"].read()
    result = decode_agent_response(raw)
    if include_surface and result[2]:
        surface = json.loads(raw).get("clarificationSurface")
        if isinstance(surface, list) and len(surface) == 2:
            encoded = json.dumps(surface, separators=(",", ":"))
            if len(encoded) <= 4096:
                return (*result, encoded)
    return result
