"""Runtime-specific effective grants in the bounded release profiles."""

import hashlib
import unittest

from infrastructure.release_permissions import build_permissions
from tests import test_release_permissions as permissions


class RuntimeReleasePermissionsTests(unittest.TestCase):
    def setUp(self):
        self.policies = build_permissions(permissions.configuration())

    def test_runtime_wildcard_is_only_regional_creation_and_list(self):
        policy = self.policies["apply"]
        create_context = {
            "aws:CalledViaFirst": "cloudformation.amazonaws.com",
            "aws:RequestedRegion": "us-east-1",
            "aws:RequestTag/aws:cloudformation:logical-id": "Runtime",
            "aws:RequestTag/aws:cloudformation:stack-name": "ambient-agent-runtime",
        }
        self.assertTrue(
            permissions.allows(
                policy,
                "bedrock-agentcore:CreateAgentRuntime",
                "*",
                create_context,
            )
        )
        for changed in (
            {**create_context, "aws:RequestedRegion": "us-west-2"},
            {**create_context, "aws:CalledViaFirst": "lambda.amazonaws.com"},
            {
                **create_context,
                "aws:RequestTag/aws:cloudformation:stack-name": "other-stack",
            },
            {
                **create_context,
                "aws:RequestTag/aws:cloudformation:logical-id": "Other",
            },
            {"aws:RequestedRegion": "us-east-1"},
        ):
            self.assertFalse(
                permissions.allows(
                    policy,
                    "bedrock-agentcore:CreateAgentRuntime",
                    "*",
                    changed,
                )
            )
        self.assertTrue(
            permissions.allows(
                policy,
                "bedrock-agentcore:PassCapacityProvider",
                "*",
                create_context,
            )
        )
        self.assertFalse(
            permissions.allows(
                policy,
                "bedrock-agentcore:PassCapacityProvider",
                "*",
                {"aws:RequestedRegion": "us-east-1"},
            )
        )
        self.assertFalse(
            permissions.allows(
                self.policies["plan"],
                "bedrock-agentcore:PassCapacityProvider",
                "*",
            )
        )
        wildcard_runtime = f"arn:aws:bedrock-agentcore:us-east-1:{permissions.ACCOUNT}:runtime/*"
        self.assertTrue(
            permissions.allows(
                policy,
                "bedrock-agentcore:CreateAgentRuntimeEndpoint",
                wildcard_runtime,
                create_context,
            )
        )
        self.assertFalse(
            permissions.allows(
                policy, "bedrock-agentcore:CreateAgentRuntimeEndpoint", wildcard_runtime, {}
            )
        )
        self.assertTrue(
            permissions.allows(
                policy, "bedrock-agentcore:TagResource", wildcard_runtime, create_context
            )
        )
        self.assertFalse(
            permissions.allows(policy, "bedrock-agentcore:TagResource", wildcard_runtime, {})
        )
        runtime = (
            "arn:aws:bedrock-agentcore:us-east-1:"
            f"{permissions.ACCOUNT}:runtime/ambient_cell_agent-Ab12345678"
        )
        self.assertTrue(permissions.allows(policy, "bedrock-agentcore:UpdateAgentRuntime", runtime))
        for wrong in (
            runtime + "x",
            runtime.replace(permissions.ACCOUNT, "111111111111"),
            runtime.replace("ambient_cell_agent", "other"),
        ):
            self.assertFalse(
                permissions.allows(policy, "bedrock-agentcore:UpdateAgentRuntime", wrong)
            )

    def test_executor_policy_metadata_reads_use_the_validated_one_digit_namespace(self):
        suffix = hashlib.sha256(permissions.BOUNDARY.encode()).hexdigest()[:10]
        expected = f"{permissions.BOUNDARY}-execution-{suffix}-1"
        self.assertTrue(
            permissions.allows(self.policies["apply"], "iam:GetPolicyVersion", expected)
        )
        self.assertFalse(
            permissions.allows(self.policies["apply"], "iam:GetPolicyVersion", expected + "0")
        )

    def test_apply_can_only_create_the_precommissioned_identity_service_role(self):
        policy = self.policies["apply"]
        service = "runtime-identity.bedrock-agentcore.amazonaws.com"
        slr = (
            f"arn:aws:iam::{permissions.ACCOUNT}:role/aws-service-role/{service}/"
            "AWSServiceRoleForBedrockAgentCoreRuntimeIdentity"
        )
        context = {"iam:AWSServiceName": service}
        self.assertTrue(permissions.allows(policy, "iam:CreateServiceLinkedRole", slr, context))
        for wrong_resource, wrong_context in (
            (slr, {}),
            (slr, {"iam:AWSServiceName": "network.bedrock-agentcore.amazonaws.com"}),
            (slr.replace(permissions.ACCOUNT, "111111111111"), context),
            (
                slr.replace(
                    "runtime-identity.bedrock-agentcore.amazonaws.com/"
                    "AWSServiceRoleForBedrockAgentCoreRuntimeIdentity",
                    "network.bedrock-agentcore.amazonaws.com/"
                    "AWSServiceRoleForBedrockAgentCoreNetwork",
                ),
                {"iam:AWSServiceName": "network.bedrock-agentcore.amazonaws.com"},
            ),
        ):
            self.assertFalse(
                permissions.allows(
                    policy,
                    "iam:CreateServiceLinkedRole",
                    wrong_resource,
                    wrong_context,
                )
            )
        self.assertFalse(permissions.allows(policy, "iam:CreateRole", slr, context))
        self.assertFalse(
            permissions.allows(
                self.policies["plan"],
                "iam:CreateServiceLinkedRole",
                slr,
                context,
            )
        )
        extra = {"Statement": [{"Effect": "Allow", "Action": ["iam:*"], "Resource": "*"}]}
        self.assertTrue(permissions.allows(extra, "iam:CreateRole", permissions.ROLE))
        self.assertFalse(permissions.allows(policy, "iam:CreateRole", permissions.ROLE))


if __name__ == "__main__":
    unittest.main()
