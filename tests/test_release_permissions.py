"""Offline effective grants and rejected release permission configurations."""

import copy
import fnmatch
import hashlib
import json
import unittest

from infrastructure.bootstrap_policies import role_path
from infrastructure.release_permissions import AWS_POLICIES, build_permissions

ACCOUNT = "619827396949"
BOUNDARY = f"arn:aws:iam::{ACCOUNT}:policy/ambient-sandbox-application-boundary"
ROLE = f"arn:aws:iam::{ACCOUNT}:role/ambient-agent-runtime/ambient_cell_agent-execution"


def configuration():
    suffix = hashlib.sha256(BOUNDARY.encode()).hexdigest()[:10]
    return {
        "account": ACCOUNT,
        "region": "us-east-1",
        "bucket": f"cdk-hnb659fds-assets-{ACCOUNT}-us-east-1",
        "application_boundary_arn": BOUNDARY,
        "runtime_name": "ambient_cell_agent",
        "role_arns": [f"arn:aws:iam::{ACCOUNT}:role{role_path(BOUNDARY)}application"],
        "policy_arns": [BOUNDARY, *sorted(AWS_POLICIES)]
        + [f"{BOUNDARY}-execution-{suffix}-{i}" for i in (1, 2, 3)],
        "scheduler_rule_arn": f"arn:aws:events:us-east-1:{ACCOUNT}:rule/amb-sandbox-MultiAgent-ambsandboxSchedulerRuleBB52F-EMcl2I0px6lv",
        "queue_arn": f"arn:aws:sqs:us-east-1:{ACCOUNT}:amb-sandbox-job-execution-queue",
        "task_table_arn": f"arn:aws:dynamodb:us-east-1:{ACCOUNT}:table/amb-sandbox-job-registry",
        "code_kms_key_arn": f"arn:aws:kms:us-east-1:{ACCOUNT}:key/0cc14010-5432-4e90-a495-d515cf1b20bc",
    }


def allows(policy, action, resource, context=None):
    context = context or {}
    for statement in policy["Statement"]:
        resources = statement["Resource"]
        resources = [resources] if isinstance(resources, str) else resources
        if action not in statement["Action"] or not any(
            fnmatch.fnmatchcase(resource, r) for r in resources
        ):
            continue
        accepted = True
        for operator, conditions in statement.get("Condition", {}).items():
            for key, expected in conditions.items():
                actual = context.get(key)
                if operator == "Null":
                    matched = (actual is None) == (expected == "true")
                elif operator == "StringEquals":
                    matched = actual == expected
                elif operator == "StringLike":
                    patterns = expected if isinstance(expected, list) else [expected]
                    matched = isinstance(actual, str) and any(
                        fnmatch.fnmatchcase(actual, pattern) for pattern in patterns
                    )
                else:
                    raise AssertionError(operator)
                accepted = accepted and matched
        if accepted:
            return True
    return False


class ReleasePermissionsTests(unittest.TestCase):
    def setUp(self):
        self.config = configuration()
        self.policies = build_permissions(self.config)

    def test_all_documents_fit_managed_boundary_limit(self):
        for policy in self.policies.values():
            self.assertLessEqual(len(json.dumps(policy, separators=(",", ":"))), 6144)

    def test_no_assumption_or_paid_invocation_in_any_action(self):
        for policy in self.policies.values():
            for action in (
                "sts:AssumeRole",
                "bedrock:InvokeModel",
                "bedrock-agentcore:InvokeAgentRuntime",
            ):
                self.assertFalse(allows(policy, action, ROLE))

    def test_conditional_publication_and_no_delete(self):
        resource = f"arn:aws:s3:::{self.config['bucket']}/" + "a" * 64 + ".zip"
        plan = self.policies["plan"]
        self.assertTrue(allows(plan, "s3:PutObject", resource, {"s3:if-none-match": "*"}))
        self.assertFalse(allows(plan, "s3:PutObject", resource))
        self.assertFalse(allows(plan, "s3:DeleteObject", resource))
        self.assertFalse(
            allows(
                plan,
                "s3:PutObject",
                resource.replace(ACCOUNT, "111111111111"),
                {"s3:if-none-match": "*"},
            )
        )

    def test_change_sets_require_stack_role_and_name_bindings(self):
        plan = self.policies["plan"]
        stack = f"arn:aws:cloudformation:us-east-1:{ACCOUNT}:stack/amb-sandbox-MultiAgent/abc"
        context = {
            "cloudformation:ChangeSetName": "ambient-release-test",
            "cloudformation:RoleArn": f"arn:aws:iam::{ACCOUNT}:role/cdk-hnb659fds-cfn-exec-role-{ACCOUNT}-us-east-1",
        }
        self.assertTrue(allows(plan, "cloudformation:CreateChangeSet", stack, context))
        self.assertFalse(allows(plan, "cloudformation:ExecuteChangeSet", stack, context))
        self.assertFalse(allows(plan, "cloudformation:CreateChangeSet", stack, {}))
        self.assertFalse(
            allows(
                plan,
                "cloudformation:CreateChangeSet",
                stack.replace("MultiAgent", "Other"),
                context,
            )
        )
        self.assertTrue(
            allows(
                plan,
                "cloudformation:CreateChangeSet",
                stack.replace("amb-sandbox-MultiAgent", "CDKToolkit"),
                {"cloudformation:ChangeSetName": "ambient-release-test"},
            )
        )
        self.assertFalse(
            allows(
                plan,
                "cloudformation:CreateChangeSet",
                stack.replace("amb-sandbox-MultiAgent", "CDKToolkit"),
                context,
            )
        )

    def test_iam_writes_only_apply_exact_objects(self):
        for name, policy in self.policies.items():
            self.assertEqual(allows(policy, "iam:PutRolePolicy", ROLE), name == "apply")
            self.assertEqual(allows(policy, "iam:CreatePolicyVersion", BOUNDARY), name == "apply")
            self.assertFalse(allows(policy, "iam:PutRolePolicy", ROLE + "-other"))
            self.assertFalse(allows(policy, "iam:CreatePolicyVersion", BOUNDARY + "-other"))
            self.assertFalse(allows(policy, "iam:DeleteRolePermissionsBoundary", ROLE))
        self.assertFalse(allows(self.policies["apply"], "iam:CreateRole", ROLE))
        self.assertTrue(
            allows(
                self.policies["apply"],
                "iam:CreateRole",
                ROLE,
                {
                    "iam:PermissionsBoundary": ROLE.replace(":role/", ":policy/").replace(
                        "-execution", "-boundary"
                    )
                },
            )
        )

    def test_runtime_wildcard_is_only_regional_creation_and_list(self):
        policy = self.policies["apply"]
        self.assertTrue(
            allows(
                policy,
                "bedrock-agentcore:CreateAgentRuntime",
                "*",
                {"aws:RequestedRegion": "us-east-1"},
            )
        )
        self.assertFalse(
            allows(
                policy,
                "bedrock-agentcore:CreateAgentRuntime",
                "*",
                {"aws:RequestedRegion": "us-west-2"},
            )
        )
        runtime = (
            f"arn:aws:bedrock-agentcore:us-east-1:{ACCOUNT}:runtime/ambient_cell_agent-Ab12345678"
        )
        self.assertTrue(allows(policy, "bedrock-agentcore:UpdateAgentRuntime", runtime))
        for wrong in (
            runtime + "x",
            runtime.replace(ACCOUNT, "111111111111"),
            runtime.replace("ambient_cell_agent", "other"),
        ):
            self.assertFalse(allows(policy, "bedrock-agentcore:UpdateAgentRuntime", wrong))

    def test_kms_requires_key_service_account_and_object_context(self):
        context = {
            "kms:ViaService": "s3.us-east-1.amazonaws.com",
            "kms:CallerAccount": ACCOUNT,
            "kms:EncryptionContext:aws:s3:arn": f"arn:aws:s3:::{self.config['bucket']}/asset.zip",
        }
        for policy in self.policies.values():
            self.assertTrue(allows(policy, "kms:Decrypt", self.config["code_kms_key_arn"], context))
            for key in context:
                changed = {**context, key: "wrong"}
                self.assertFalse(
                    allows(policy, "kms:Decrypt", self.config["code_kms_key_arn"], changed)
                )
            self.assertFalse(
                allows(policy, "kms:CreateGrant", self.config["code_kms_key_arn"], context)
            )

    def test_foreign_or_wildcard_inputs_rejected(self):
        for key in (
            "scheduler_rule_arn",
            "queue_arn",
            "task_table_arn",
            "code_kms_key_arn",
            "application_boundary_arn",
        ):
            for value in (
                "*",
                self.config[key].replace(ACCOUNT, "111111111111"),
                self.config[key].replace("us-east-1", "us-west-2"),
            ):
                if value == self.config[key]:
                    continue
                bad = {**self.config, key: value}
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    build_permissions(bad)
        for key in ("role_arns", "policy_arns"):
            bad = copy.deepcopy(self.config)
            bad[key] = [
                f"arn:aws:iam::{ACCOUNT}:{'role' if key == 'role_arns' else 'policy'}/Admin"
            ]
            with self.assertRaises(ValueError):
                build_permissions(bad)

    def test_pass_role_only_selected_service_and_exact_role(self):
        policy = self.policies["apply"]
        self.assertTrue(
            allows(
                policy,
                "iam:PassRole",
                ROLE,
                {"iam:PassedToService": "bedrock-agentcore.amazonaws.com"},
            )
        )
        self.assertFalse(
            allows(policy, "iam:PassRole", ROLE, {"iam:PassedToService": "lambda.amazonaws.com"})
        )
        self.assertFalse(
            allows(
                policy,
                "iam:PassRole",
                ROLE + "-other",
                {"iam:PassedToService": "bedrock-agentcore.amazonaws.com"},
            )
        )

    def test_service_linked_role_and_workload_identity_scope(self):
        policy = self.policies["apply"]
        slr = f"arn:aws:iam::{ACCOUNT}:role/aws-service-role/runtime-identity.bedrock-agentcore.amazonaws.com/AWSServiceRoleForBedrockAgentCoreRuntimeIdentity"
        self.assertTrue(
            allows(
                policy,
                "iam:CreateServiceLinkedRole",
                slr,
                {"iam:AWSServiceName": "runtime-identity.bedrock-agentcore.amazonaws.com"},
            )
        )
        self.assertFalse(
            allows(
                policy,
                "iam:CreateServiceLinkedRole",
                slr,
                {"iam:AWSServiceName": "ec2.amazonaws.com"},
            )
        )
        directory = (
            f"arn:aws:bedrock-agentcore:us-east-1:{ACCOUNT}:workload-identity-directory/default"
        )
        for resource in (directory, directory + "/workload-identity/ambient_cell_agent-generated"):
            self.assertTrue(allows(policy, "bedrock-agentcore:CreateWorkloadIdentity", resource))
            self.assertTrue(allows(policy, "bedrock-agentcore:DeleteWorkloadIdentity", resource))
            self.assertFalse(
                allows(
                    policy,
                    "bedrock-agentcore:DeleteWorkloadIdentity",
                    resource.replace(ACCOUNT, "111111111111"),
                )
            )
            self.assertFalse(
                allows(self.policies["plan"], "bedrock-agentcore:CreateWorkloadIdentity", resource)
            )

    def test_encryption_discovery_is_separate_from_key_use(self):
        for policy in self.policies.values():
            self.assertTrue(allows(policy, "kms:DescribeKey", self.config["code_kms_key_arn"]))
            self.assertTrue(
                allows(
                    policy, "s3:GetEncryptionConfiguration", f"arn:aws:s3:::{self.config['bucket']}"
                )
            )
            self.assertFalse(allows(policy, "kms:Decrypt", self.config["code_kms_key_arn"]))

    def test_wildcard_reads_do_not_grant_cdk_role_writes(self):
        cdk = f"arn:aws:iam::{ACCOUNT}:role/cdk-hnb659fds-cfn-exec-role-{ACCOUNT}-us-east-1"
        for policy in self.policies.values():
            self.assertTrue(allows(policy, "iam:GetRole", cdk))
            self.assertFalse(allows(policy, "iam:PutRolePolicy", cdk))
            self.assertFalse(allows(policy, "iam:UpdateAssumeRolePolicy", cdk))
            self.assertFalse(allows(policy, "iam:GetRole", cdk.replace(ACCOUNT, "111111111111")))

    def test_apply_reads_published_receipts_without_publication_authority(self):
        policy = self.policies["apply"]
        bucket = f"arn:aws:s3:::{self.config['bucket']}"
        for resource in (
            bucket + "/" + "a" * 64 + ".zip",
            bucket + "/ambient-operational-templates/template.json",
        ):
            self.assertTrue(allows(policy, "s3:GetObject", resource))
            self.assertTrue(allows(policy, "s3:GetObjectVersion", resource))
            self.assertFalse(allows(policy, "s3:PutObject", resource, {"s3:if-none-match": "*"}))
            self.assertFalse(
                allows(policy, "s3:GetObject", resource.replace(ACCOUNT, "111111111111"))
            )
        self.assertFalse(allows(policy, "s3:GetObject", bucket + "/unrelated.json"))
        self.assertFalse(allows(policy, "sts:AssumeRole", ROLE))
        self.assertFalse(allows(policy, "iam:PutRolePolicy", ROLE + "-other"))

    def test_apply_lambda_metadata_namespace_is_read_only(self):
        function = f"arn:aws:lambda:us-east-1:{ACCOUNT}:function:amb-sandbox-agent-management"
        self.assertTrue(allows(self.policies["apply"], "lambda:GetFunctionConfiguration", function))
        self.assertFalse(allows(self.policies["apply"], "lambda:UpdateFunctionCode", function))
        self.assertFalse(
            allows(
                self.policies["apply"],
                "lambda:GetFunctionConfiguration",
                function.replace("amb-sandbox-", "other-"),
            )
        )

    def test_apply_change_set_name_accepts_bound_immutable_arn(self):
        policy = self.policies["apply"]
        prefix = f"arn:aws:cloudformation:us-east-1:{ACCOUNT}:"
        names = (
            "ambient-release-reviewed",
            prefix + "changeSet/ambient-release-reviewed/identifier",
        )
        for stack_name in ("CDKToolkit", "amb-sandbox-MultiAgent", "ambient-agent-runtime"):
            stack = prefix + f"stack/{stack_name}/identifier"
            for name in names:
                context = {"cloudformation:ChangeSetName": name}
                self.assertTrue(allows(policy, "cloudformation:ExecuteChangeSet", stack, context))
                for foreign in (
                    stack.replace(ACCOUNT, "111111111111"),
                    stack.replace("us-east-1", "us-west-2"),
                    stack.replace(stack_name + "/", stack_name + "-Nested/"),
                ):
                    self.assertFalse(
                        allows(policy, "cloudformation:ExecuteChangeSet", foreign, context)
                    )
            for name in ("unreviewed", prefix + "changeSet/unreviewed/identifier"):
                self.assertFalse(
                    allows(
                        policy,
                        "cloudformation:ExecuteChangeSet",
                        stack,
                        {"cloudformation:ChangeSetName": name},
                    )
                )
        self.assertFalse(
            allows(
                policy,
                "cloudformation:ExecuteChangeSet",
                prefix + "stack/amb-sandbox/id",
                {"cloudformation:ChangeSetName": names[1]},
            )
        )
