"""Agent registration keeps strict ARN validation while accepting pasted whitespace."""

import json
import os
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("AGENT_REGISTRY_TABLE", "test-agents")
os.environ.setdefault("REGION", "us-east-1")
os.environ.setdefault("ALLOWED_ORIGIN", "https://example.test")

from ambient_cell.platform import agent_management


class AgentRegistrationTests(unittest.TestCase):
    def test_trims_runtime_arn_before_strict_validation(self):
        table = Mock()
        body = {
            "agentName": "Ambient Cell Agent",
            "agentArn": "  arn:aws:bedrock-agentcore:us-east-1:619827396949:runtime/ambient_cell_agent-B1TeTVF2zY  ",
            "agentType": "user_initiated",
        }
        with patch.object(agent_management, "agent_table", table):
            response = agent_management.register_agent("user", body)
        self.assertEqual(response["statusCode"], 201)
        self.assertEqual(
            table.put_item.call_args.kwargs["Item"]["agentArn"],
            body["agentArn"].strip(),
        )

    def test_rejects_embedded_or_non_string_arn(self):
        base = {"agentName": "Agent", "agentType": "user_initiated"}
        for value in ("arn:aws:bedrock-agentcore:us-east-1:619827396949:runtime/bad ARN", 7):
            with self.subTest(value=value):
                response = agent_management.register_agent("user", {**base, "agentArn": value})
                self.assertEqual(response["statusCode"], 400)
                self.assertEqual(json.loads(response["body"])["error"], "Invalid agent ARN format")


if __name__ == "__main__":
    unittest.main()
