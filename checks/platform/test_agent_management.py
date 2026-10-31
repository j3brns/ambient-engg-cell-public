"""Agent registration keeps strict ARN validation while accepting pasted whitespace."""

import json
import os
from unittest.mock import Mock

import pytest

os.environ.setdefault("AGENT_REGISTRY_TABLE", "test-agents")
os.environ.setdefault("REGION", "us-east-1")
os.environ.setdefault("ALLOWED_ORIGIN", "https://example.test")

from ambient_cell.platform import agent_management


def test_trims_runtime_arn_before_strict_validation(monkeypatch):
    table = Mock()
    body = {
        "agentName": "Ambient Cell Agent",
        "agentArn": "  arn:aws:bedrock-agentcore:us-east-1:619827396949:runtime/ambient_cell_agent-B1TeTVF2zY  ",
        "agentType": "user_initiated",
    }
    monkeypatch.setattr(agent_management, "agent_table", table)

    response = agent_management.register_agent("user", body)

    assert response["statusCode"] == 201
    assert table.put_item.call_args.kwargs["Item"]["agentArn"] == body["agentArn"].strip()


@pytest.mark.parametrize(
    "agent_arn",
    ("arn:aws:bedrock-agentcore:us-east-1:619827396949:runtime/bad ARN", 7),
)
def test_rejects_embedded_or_non_string_arn(agent_arn):
    response = agent_management.register_agent(
        "user",
        {"agentName": "Agent", "agentType": "user_initiated", "agentArn": agent_arn},
    )

    assert response["statusCode"] == 400
    assert json.loads(response["body"])["error"] == "Invalid agent ARN format"
