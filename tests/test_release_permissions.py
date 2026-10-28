"""Offline effective grants and rejected release permission configurations."""

import copy
import fnmatch
import hashlib
import json
import unittest

from infrastructure.bootstrap_policies import role_path
from infrastructure.release_permissions import (
    AWS_POLICIES,
    build_permissions,
    executor_policy_documents,
)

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


def patterns(value):
    return value if isinstance(value, list) else [value]


def condition_matches(operator, actual, expected):
    if operator == "Null":
        return (actual is None) == (expected == "true")
    if operator in ("StringEquals", "ArnEquals"):
        return actual in patterns(expected)
    if operator in ("StringLike", "ArnLike"):
        return isinstance(actual, str) and any(
            fnmatch.fnmatchcase(actual, p) for p in patterns(expected)
        )
    raise AssertionError(operator)


def statement_matches(statement, action, resource, context):
    if not any(
        fnmatch.fnmatchcase(action.lower(), a.lower()) for a in patterns(statement["Action"])
    ):
        return False
    resource_matches = any(
        fnmatch.fnmatchcase(resource, r)
        for r in patterns(statement.get("Resource", statement.get("NotResource")))
    )
    if resource_matches == ("NotResource" in statement):
        return False
    return all(
        condition_matches(op, context.get(k), v)
        for op, conditions in statement.get("Condition", {}).items()
        for k, v in conditions.items()
    )


def allows(policy, action, resource, context=None):
    matched = [
        s for s in policy["Statement"] if statement_matches(s, action, resource, context or {})
    ]
    return any(s["Effect"] == "Allow" for s in matched) and not any(
        s["Effect"] == "Deny" for s in matched
    )


class ReleasePermissionsTests(unittest.TestCase):
    def setUp(self):
        self.config = configuration()
        self.policies = build_permissions(self.config)

    def test_all_documents_fit_managed_boundary_limit(self):
        for policy in self.policies.values():
            self.assertLessEqual(len(json.dumps(policy, separators=(",", ":"))), 6144)

    def test_non_apply_profiles_retain_the_reviewed_documents(self):
        expected = {
            "prepare": "666fb6277ae5455827579848899ed2837b3cb2076eb8fbabb1d0981e8375dab5",
            "plan": "5544dbfc34b6f80232fa932a008bb40b9983d600d3a380713874d3d3376b1e35",
            "verify": "51031d9a08fd99d21b1943c6a9e9b11c29e12c9a280f5502fed8dd0fdace784e",
        }
        for name, digest in expected.items():
            encoded = json.dumps(
                self.policies[name], sort_keys=True, separators=(",", ":")
            ).encode()
            self.assertEqual(hashlib.sha256(encoded).hexdigest(), digest)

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
        self.assertFalse(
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

    def test_no_profile_allows_iam_mutations_even_with_extra_identity_allow(self):
        actions = (
            "iam:CreateRole",
            "iam:PutRolePolicy",
            "iam:UpdateAssumeRolePolicy",
            "iam:CreatePolicyVersion",
            "iam:SetDefaultPolicyVersion",
            "iam:DeletePolicyVersion",
            "iam:PutRolePermissionsBoundary",
            "iam:DeleteRolePermissionsBoundary",
            "iam:AttachRolePolicy",
            "iam:CreateServiceLinkedRole",
            "sts:AssumeRole",
            "sts:AssumeRoleWithWebIdentity",
        )
        for name, policy in self.policies.items():
            supplemented = {
                "Statement": policy["Statement"]
                + [{"Effect": "Allow", "Action": ["iam:*", "sts:AssumeRole*"], "Resource": "*"}]
            }
            for action in actions:
                for resource in (
                    ROLE,
                    BOUNDARY,
                    ROLE.replace(":role/", ":policy/").replace("-execution", "-boundary"),
                ):
                    with self.subTest(profile=name, action=action, resource=resource):
                        self.assertFalse(allows(policy, action, resource))
                        if name != "apply" or not action.startswith("iam:Create"):
                            self.assertFalse(allows(supplemented, action, resource))
            for statement in policy["Statement"]:
                if statement["Effect"] == "Allow":
                    iam = [a for a in statement["Action"] if a.startswith("iam:")]
                    allowed = {
                        "iam:GetRole",
                        "iam:GetRolePolicy",
                        "iam:ListRolePolicies",
                        "iam:ListAttachedRolePolicies",
                        "iam:GetPolicy",
                        "iam:GetPolicyVersion",
                        "iam:PassRole",
                    }
                    if name == "apply":
                        allowed.add("iam:CreateServiceLinkedRole")
                    self.assertTrue(all(a in allowed for a in iam))

    def test_runtime_wildcard_is_only_regional_creation_and_list(self):
        policy = self.policies["apply"]
        create_context = {
            "aws:CalledViaFirst": "cloudformation.amazonaws.com",
            "aws:RequestedRegion": "us-east-1",
            "aws:RequestTag/aws:cloudformation:logical-id": "Runtime",
            "aws:RequestTag/aws:cloudformation:stack-name": "ambient-agent-runtime",
        }
        self.assertTrue(
            allows(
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
            self.assertFalse(allows(policy, "bedrock-agentcore:CreateAgentRuntime", "*", changed))
        self.assertTrue(
            allows(
                policy,
                "bedrock-agentcore:PassCapacityProvider",
                "*",
                create_context,
            )
        )
        self.assertFalse(
            allows(
                policy,
                "bedrock-agentcore:PassCapacityProvider",
                "*",
                {"aws:RequestedRegion": "us-east-1"},
            )
        )
        self.assertFalse(
            allows(self.policies["plan"], "bedrock-agentcore:PassCapacityProvider", "*")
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
            self.assertEqual(
                allows(policy, "kms:GenerateDataKey", self.config["code_kms_key_arn"], context),
                policy is not self.policies["apply"],
            )

    def test_executor_policy_metadata_reads_use_the_validated_one_digit_namespace(self):
        suffix = hashlib.sha256(BOUNDARY.encode()).hexdigest()[:10]
        expected = f"{BOUNDARY}-execution-{suffix}-1"
        self.assertTrue(allows(self.policies["apply"], "iam:GetPolicyVersion", expected))
        self.assertFalse(allows(self.policies["apply"], "iam:GetPolicyVersion", expected + "0"))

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

    def test_apply_can_only_create_the_precommissioned_identity_service_role(self):
        policy = self.policies["apply"]
        service = "runtime-identity.bedrock-agentcore.amazonaws.com"
        slr = (
            f"arn:aws:iam::{ACCOUNT}:role/aws-service-role/{service}/"
            "AWSServiceRoleForBedrockAgentCoreRuntimeIdentity"
        )
        context = {"iam:AWSServiceName": service}
        self.assertTrue(allows(policy, "iam:CreateServiceLinkedRole", slr, context))
        for wrong_resource, wrong_context in (
            (slr, {}),
            (slr, {"iam:AWSServiceName": "network.bedrock-agentcore.amazonaws.com"}),
            (slr.replace(ACCOUNT, "111111111111"), context),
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
                allows(
                    policy,
                    "iam:CreateServiceLinkedRole",
                    wrong_resource,
                    wrong_context,
                )
            )
        self.assertFalse(allows(policy, "iam:CreateRole", slr, context))
        self.assertFalse(allows(self.policies["plan"], "iam:CreateServiceLinkedRole", slr, context))
        # An unrelated identity allow still cannot cross the apply boundary,
        # because the boundary itself grants no other create operation.
        extra = {"Statement": [{"Effect": "Allow", "Action": ["iam:*"], "Resource": "*"}]}
        self.assertTrue(allows(extra, "iam:CreateRole", ROLE))
        self.assertFalse(allows(policy, "iam:CreateRole", ROLE))

    def test_workload_identity_scope_is_separate_from_iam_administration(self):
        policy = self.policies["apply"]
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
        for stack_name in ("amb-sandbox-MultiAgent", "ambient-agent-runtime"):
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

    def test_admin_stack_and_iam_ceiling_inventory_are_read_only(self):
        config = copy.deepcopy(self.config)
        for action in ("prepare", "plan", "apply", "verify"):
            config["role_arns"].append(
                f"arn:aws:iam::{ACCOUNT}:role/ambient-release/ambient-release-{action}"
            )
            config["policy_arns"].append(
                f"arn:aws:iam::{ACCOUNT}:policy/ambient-release/ambient-release-{action}-boundary"
            )
        profiles = build_permissions(config)
        for profile in profiles.values():
            for action in ("prepare", "plan", "apply", "verify"):
                role = f"arn:aws:iam::{ACCOUNT}:role/ambient-release/ambient-release-{action}"
                policy = f"arn:aws:iam::{ACCOUNT}:policy/ambient-release/ambient-release-{action}-boundary"
                self.assertTrue(allows(profile, "iam:GetRole", role))
                self.assertTrue(allows(profile, "iam:GetRolePolicy", role))
                self.assertTrue(allows(profile, "iam:GetPolicyVersion", policy))
                self.assertFalse(allows(profile, "iam:PutRolePolicy", role))
                self.assertFalse(allows(profile, "iam:CreatePolicyVersion", policy))
            for name in ("CDKToolkit", "ambient-release-commissioning", "amb-sandbox"):
                stack = f"arn:aws:cloudformation:us-east-1:{ACCOUNT}:stack/{name}/id"
                self.assertTrue(allows(profile, "cloudformation:GetTemplate", stack))
                for operation in (
                    "cloudformation:CreateChangeSet",
                    "cloudformation:ExecuteChangeSet",
                    "cloudformation:UpdateStack",
                    "cloudformation:DeleteStack",
                ):
                    self.assertFalse(
                        allows(
                            profile,
                            operation,
                            stack,
                            {"cloudformation:ChangeSetName": "ambient-release-test"},
                        )
                    )
        runtime = f"arn:aws:cloudformation:us-east-1:{ACCOUNT}:stack/ambient-agent-runtime/id"
        self.assertTrue(
            allows(
                profiles["plan"],
                "cloudformation:CreateChangeSet",
                runtime,
                {"cloudformation:ChangeSetName": "ambient-release-test"},
            )
        )

    def test_passed_cdk_executor_cannot_mutate_admin_ceilings(self):
        documents = executor_policy_documents(ACCOUNT, BOUNDARY).values()
        executor = {"Statement": [s for document in documents for s in document["Statement"]]}
        self.assertTrue(
            {"BoundaryImmutable", "NoBoundaryRemoval", "NoIamOutsideApplicationRoles"}
            <= {s.get("Sid") for s in executor["Statement"]}
        )
        app_role = (
            f"arn:aws:iam::{ACCOUNT}:role{role_path(BOUNDARY)}amb-sandbox-ChatExecutionRole123"
        )
        context = {"iam:PermissionsBoundary": BOUNDARY}
        self.assertTrue(allows(executor, "iam:PutRolePolicy", app_role, context))
        self.assertTrue(allows(executor, "iam:CreateRole", app_role, context))
        self.assertFalse(allows(executor, "iam:CreateRole", app_role))
        self.assertFalse(
            allows(
                executor,
                "iam:CreateRole",
                app_role,
                {"iam:PermissionsBoundary": BOUNDARY + "-wrong"},
            )
        )
        self.assertFalse(
            allows(
                executor,
                "iam:AttachRolePolicy",
                app_role,
                {**context, "iam:PolicyARN": "arn:aws:iam::aws:policy/AdministratorAccess"},
            )
        )
        self.assertFalse(allows(executor, "iam:PutRolePolicy", app_role))
        self.assertFalse(
            allows(
                executor,
                "iam:PutRolePermissionsBoundary",
                app_role,
                {"iam:PermissionsBoundary": BOUNDARY + "-other"},
            )
        )
        self.assertFalse(allows(executor, "iam:DeleteRolePermissionsBoundary", app_role, context))
        # Even an extra identity Allow cannot defeat these existing explicit denies.
        executor["Statement"].append({"Effect": "Allow", "Action": ["iam:*"], "Resource": "*"})
        admin_objects = [
            BOUNDARY,
            ROLE,
            ROLE.replace(":role/", ":policy/").replace("-execution", "-boundary"),
            f"arn:aws:iam::{ACCOUNT}:role/ambient-release/ambient-release-apply",
            f"arn:aws:iam::{ACCOUNT}:policy/ambient-release/ambient-release-apply-boundary",
            f"arn:aws:iam::{ACCOUNT}:role/cdk-hnb659fds-cfn-exec-role-{ACCOUNT}-us-east-1",
        ]
        for resource in admin_objects:
            for action in (
                "iam:CreatePolicyVersion",
                "iam:SetDefaultPolicyVersion",
                "iam:DeletePolicy",
                "iam:PutRolePolicy",
                "iam:UpdateAssumeRolePolicy",
                "iam:PutRolePermissionsBoundary",
                "iam:CreateRole",
            ):
                with self.subTest(resource=resource, action=action):
                    self.assertFalse(allows(executor, action, resource, context))
