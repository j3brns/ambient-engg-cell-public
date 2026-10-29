"""Live-state acceptance rejects drift using bounded, read-only SDK doubles."""

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from scripts import release_authorization as auth
from scripts import release_live as live

ACCOUNT = "111111111111"
ROLE = f"arn:aws:iam::{ACCOUNT}:role/ambient-agent-runtime/agent-execution"
BOUNDARY = f"arn:aws:iam::{ACCOUNT}:policy/ambient-agent-runtime/agent-boundary"
RUNTIME = f"arn:aws:bedrock-agentcore:us-east-1:{ACCOUNT}:runtime/agent-abcdefghij"
STACK = f"arn:aws:cloudformation:us-east-1:{ACCOUNT}:stack/ambient-agent-runtime/abc"
TRUST = {
    "Version": "2012-10-17",
    "Statement": [
        {
            "Effect": "Allow",
            "Action": ["sts:AssumeRole"],
            "Principal": {"Service": "bedrock-agentcore.amazonaws.com"},
        }
    ],
}
POLICY = {
    "Version": "2012-10-17",
    "Statement": [{"Effect": "Deny", "Action": ["iam:*"], "Resource": "*"}],
}


class LiveTests(unittest.TestCase):
    def setUp(self):
        proof = patch.object(live, "verify_executor_snapshot")
        proof.start()
        self.addCleanup(proof.stop)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.services = {
            name: Mock()
            for name in ("iam", "cloudformation", "lambda", "events", "bedrock-agentcore-control")
        }
        self.clients = self.services.__getitem__
        self.resources = [
            {
                "logical_id": "RuntimeRole",
                "physical_id": "agent-execution",
                "type": "AWS::IAM::Role",
            },
            {
                "logical_id": "RuntimeBoundary",
                "physical_id": BOUNDARY,
                "type": "AWS::IAM::ManagedPolicy",
            },
        ]
        self.role = {
            "Arn": ROLE,
            "RoleId": "AROAABC123",
            "Path": "/ambient-agent-runtime/",
            "AssumeRolePolicyDocument": copy.deepcopy(TRUST),
            "PermissionsBoundary": {"PermissionsBoundaryArn": BOUNDARY},
        }
        iam = self.clients("iam")
        iam.get_role.side_effect = lambda **kw: {"Role": copy.deepcopy(self.role)}
        iam.list_attached_role_policies.return_value = {
            "AttachedPolicies": [],
            "IsTruncated": False,
        }
        iam.list_role_policies.return_value = {
            "PolicyNames": ["RuntimeAccess"],
            "IsTruncated": False,
        }
        iam.get_role_policy.return_value = {"PolicyDocument": copy.deepcopy(POLICY)}
        iam.get_policy.return_value = {"Policy": {"DefaultVersionId": "v1"}}
        iam.get_policy_version.return_value = {"PolicyVersion": {"Document": copy.deepcopy(POLICY)}}
        self.cfn = self.clients("cloudformation")
        self.stack = {
            "StackId": STACK,
            "StackStatus": "UPDATE_COMPLETE",
            "Outputs": [
                {"OutputKey": "AgentRuntimeArn", "OutputValue": RUNTIME},
                {"OutputKey": "AgentRuntimeId", "OutputValue": "agent-abcdefghij"},
                {"OutputKey": "RuntimeRoleArn", "OutputValue": ROLE},
            ],
        }
        self.cfn.describe_stacks.side_effect = lambda **kw: {"Stacks": [copy.deepcopy(self.stack)]}
        self.cfn.list_stack_resources.side_effect = lambda **kw: {
            "StackResourceSummaries": [
                {
                    "LogicalResourceId": r["logical_id"],
                    "PhysicalResourceId": r["physical_id"],
                    "ResourceType": r["type"],
                }
                for r in self.resources
            ]
        }

    def write(self, name, value):
        (self.root / name).write_text(json.dumps(value))

    def test_capture_paginates_and_rejects_unbound_identity(self):
        iam = self.clients("iam")
        iam.list_role_policies.side_effect = [
            {"PolicyNames": [], "IsTruncated": True, "Marker": "next"},
            {"PolicyNames": ["RuntimeAccess"], "IsTruncated": False},
        ]
        value = auth.capture_authorization(self.clients, self.resources, ACCOUNT)
        self.assertEqual(value["roles"][ROLE]["inline"], {"RuntimeAccess": POLICY})
        self.assertEqual(iam.list_role_policies.call_args.kwargs["Marker"], "next")
        value["roles"][ROLE]["boundary"] = f"arn:aws:iam::{ACCOUNT}:policy/unobserved"
        with self.assertRaises(ValueError):
            auth.validate_authorization(value, ACCOUNT)

    def test_truncated_or_looping_inventory_cannot_pass(self):
        client = Mock()
        for response in (
            {"Items": [], "IsTruncated": True},
            {"Items": [], "IsTruncated": True, "Marker": "same"},
        ):
            client.list.return_value = response
            with self.assertRaises(ValueError):
                list(auth.pages(client, "list", "Items"))

    def test_role_and_managed_policy_drift_are_rejected(self):
        expected = auth.capture_authorization(self.clients, self.resources, ACCOUNT)
        changes = [
            lambda x: x["roles"][ROLE].update(role_id="AROAREPLACED"),
            lambda x: x["roles"][ROLE].update(boundary=None),
            lambda x: x["roles"][ROLE]["trust"]["Statement"][0].update(Principal="*"),
            lambda x: x["roles"][ROLE]["inline"].update(Unreviewed=POLICY),
            lambda x: x["policies"][BOUNDARY].update(version="v2"),
            lambda x: x["policies"][BOUNDARY]["document"]["Statement"][0].update(Effect="Allow"),
        ]
        for change in changes:
            actual = copy.deepcopy(expected)
            change(actual)
            with self.subTest(change=change), self.assertRaises(ValueError):
                auth.compare_authorization(actual, expected)

    def test_literal_grant_delta_preserves_resolved_existing_grants(self):
        old = {
            "Statement": [
                {
                    "Effect": "Allow",
                    "Action": "s3:GetObject",
                    "Resource": {"Fn::GetAtt": ["Bucket", "Arn"]},
                },
                {
                    "Effect": "Allow",
                    "Action": ["bedrock-agentcore:InvokeAgentRuntime"],
                    "Resource": "*",
                },
            ]
        }
        new = copy.deepcopy(old)
        new["Statement"][1]["Resource"] = RUNTIME
        actual = copy.deepcopy(old)
        actual["Statement"][0]["Resource"] = "arn:aws:s3:::owned/*"
        result = auth.update_document(actual, old, new)
        self.assertEqual(result["Statement"][0], actual["Statement"][0])
        self.assertEqual(result["Statement"][1]["Resource"], RUNTIME)
        new["Statement"][1]["Resource"] = {"Ref": "Unexpected"}
        with self.assertRaises(ValueError):
            auth.update_document(actual, old, new)

    def test_snapshot_identity_and_authorization_are_checked_on_preflight(self):
        template = {
            "Resources": {
                "RuntimeBoundary": {
                    "Type": "AWS::IAM::ManagedPolicy",
                    "Properties": {"PolicyDocument": POLICY},
                }
            }
        }
        self.write("before.json", template)
        self.write(
            "authorization.json", auth.capture_authorization(self.clients, self.resources, ACCOUNT)
        )
        self.cfn.get_template.return_value = {"TemplateBody": template}
        packet = {
            "account": ACCOUNT,
            "snapshots": {
                "ambient-release-commissioning": {
                    "stack_id": STACK,
                    "template": "before.json",
                    "resources": self.resources,
                    "authorization": "authorization.json",
                }
            },
        }
        plan = {"change_sets": []}
        self.assertEqual(
            live.verify_authorization(self.root, packet, plan, self.clients, False)[
                "roles_verified"
            ],
            1,
        )
        self.role["AssumeRolePolicyDocument"]["Statement"][0]["Principal"] = "*"
        with self.assertRaises(ValueError):
            live.verify_authorization(self.root, packet, plan, self.clients, False)
        self.role["AssumeRolePolicyDocument"] = TRUST
        self.stack["StackId"] += "-replaced"
        with self.assertRaises(ValueError):
            live.verify_authorization(self.root, packet, plan, self.clients, False)

    def runtime_fixture(self):
        props = {
            "AgentRuntimeName": "agent",
            "RoleArn": ROLE,
            "EnvironmentVariables": {"OTEL_SDK_DISABLED": "true"},
            "PlatformVersion": "V1",
            "ProtocolConfiguration": "HTTP",
            "LifecycleConfiguration": {"IdleRuntimeSessionTimeout": 60, "MaxLifetime": 300},
            "AgentRuntimeArtifact": {
                "CodeConfiguration": {
                    "Code": {
                        "S3": {"Bucket": "code", "Prefix": "source.zip", "VersionId": "version"}
                    },
                    "Runtime": "PYTHON_3_13",
                    "EntryPoint": ["app.py"],
                }
            },
        }
        template = {
            "Resources": {
                "Runtime": {"Type": "AWS::BedrockAgentCore::Runtime", "Properties": props},
            }
        }
        admin_resources = copy.deepcopy(self.resources)
        self.write(
            "admin-authorization.json",
            auth.capture_authorization(self.clients, admin_resources, ACCOUNT),
        )
        self.resources.clear()
        self.write("runtime.json", template)
        self.cfn.get_template.return_value = {"TemplateBody": template}
        self.resources.append(
            {
                "logical_id": "Runtime",
                "physical_id": RUNTIME,
                "type": "AWS::BedrockAgentCore::Runtime",
            }
        )
        current = {
            "agentRuntimeArn": RUNTIME,
            "agentRuntimeId": "agent-abcdefghij",
            "agentRuntimeName": "agent",
            "agentRuntimeVersion": "1",
            "roleArn": ROLE,
            "status": "READY",
            "environmentVariables": props["EnvironmentVariables"],
            "protocolConfiguration": {"serverProtocol": "HTTP"},
            "metadataConfiguration": {"requireMMDSV2": True},
            "networkConfiguration": {"networkMode": "PUBLIC"},
            "platformVersion": "V1",
            "lifecycleConfiguration": {"idleRuntimeSessionTimeout": 60, "maxLifetime": 300},
            "agentRuntimeArtifact": {
                "codeConfiguration": {
                    "code": {
                        "s3": {"bucket": "code", "prefix": "source.zip", "versionId": "version"}
                    },
                    "runtime": "PYTHON_3_13",
                    "entryPoint": ["app.py"],
                }
            },
        }
        endpoint = {
            "agentRuntimeArn": RUNTIME,
            "agentRuntimeEndpointArn": RUNTIME + "/runtime-endpoint/DEFAULT",
            "name": "DEFAULT",
            "status": "READY",
            "liveVersion": "1",
            "targetVersion": "1",
        }
        self.clients("bedrock-agentcore-control").get_agent_runtime.return_value = current
        self.clients("bedrock-agentcore-control").get_agent_runtime_endpoint.return_value = endpoint
        packet = {
            "account": ACCOUNT,
            "region": "us-east-1",
            "config": {"runtime_name": "agent"},
            "snapshots": {
                "ambient-release-commissioning": {
                    "resources": admin_resources,
                    "authorization": "admin-authorization.json",
                }
            },
        }
        plan = {
            "change_sets": [
                {
                    "stack_name": "ambient-agent-runtime",
                    "stack_id": STACK,
                    "template": "runtime.json",
                }
            ]
        }
        return packet, plan, current, endpoint

    def test_runtime_requires_ready_version_exact_code_environment_and_iam(self):
        packet, plan, current, endpoint = self.runtime_fixture()
        self.assertTrue(live.runtime_state(self.root, packet, plan, self.clients)["default_ready"])
        endpoint.pop("targetVersion")
        self.assertTrue(live.runtime_state(self.root, packet, plan, self.clients)["default_ready"])
        endpoint["targetVersion"] = "1"
        original = copy.deepcopy(current)
        for key, value in [
            ("status", "CREATING"),
            ("roleArn", ROLE + "other"),
            ("environmentVariables", {}),
            ("networkConfiguration", {"networkMode": "VPC"}),
            ("metadataConfiguration", {"requireMMDSV2": False}),
            ("platformVersion", "V2"),
            ("agentRuntimeArtifact", {}),
        ]:
            current[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                live.runtime_state(self.root, packet, plan, self.clients)
            current.clear()
            current.update(copy.deepcopy(original))
        endpoint["liveVersion"] = "2"
        with self.assertRaises(ValueError):
            live.runtime_state(self.root, packet, plan, self.clients)
        endpoint["liveVersion"] = "1"
        self.clients("iam").get_policy_version.return_value["PolicyVersion"]["Document"] = {
            "Statement": [{"Effect": "Allow", "Action": "*", "Resource": "*"}]
        }
        with self.assertRaises(ValueError):
            live.runtime_state(self.root, packet, plan, self.clients)

    def application_fixture(self):
        resources, physical, configurations = {}, [], {}
        for logical, suffix in (
            ("Chat", "chat-execution"),
            ("Worker", "job-execution"),
            ("Scheduler", "scheduler"),
        ):
            name = "amb-sandbox-" + suffix
            resources[logical] = {
                "Type": "AWS::Lambda::Function",
                "Properties": {
                    "FunctionName": name,
                    "Handler": logical + ".handler",
                    "Runtime": "python3.13",
                    "Role": {"Fn::GetAtt": ["RuntimeRole", "Arn"]},
                },
            }
            physical.append(
                {"logical_id": logical, "physical_id": name, "type": "AWS::Lambda::Function"}
            )
            configurations[name] = {
                "FunctionArn": f"arn:aws:lambda:us-east-1:{ACCOUNT}:function:{name}",
                "Role": ROLE,
                "Handler": logical + ".handler",
                "Runtime": "python3.13",
                "State": "Active",
                "LastUpdateStatus": "Successful",
            }
        physical += self.resources + [
            {
                "logical_id": "Queue",
                "physical_id": "https://sqs.us-east-1.amazonaws.com/111111111111/jobs",
                "type": "AWS::SQS::Queue",
            },
            {"logical_id": "Rule", "physical_id": "schedule", "type": "AWS::Events::Rule"},
        ]
        resources["Mapping"] = {
            "Type": "AWS::Lambda::EventSourceMapping",
            "Properties": {
                "EventSourceArn": {"Fn::GetAtt": ["Queue", "Arn"]},
                "ScalingConfig": {"MaximumConcurrency": 2},
            },
        }
        resources["Rule"] = {
            "Type": "AWS::Events::Rule",
            "Properties": {
                "State": "ENABLED",
                "ScheduleExpression": "rate(1 minute)",
                "Targets": [{"Id": "target"}],
            },
        }
        self.cfn.get_template.return_value = {"TemplateBody": {"Resources": resources}}
        self.clients("lambda").get_function_configuration.side_effect = lambda FunctionName: (
            configurations[FunctionName]
        )
        self.clients("lambda").get_function_concurrency.return_value = {}
        mapping = {
            "FunctionArn": configurations["amb-sandbox-job-execution"]["FunctionArn"],
            "EventSourceArn": f"arn:aws:sqs:us-east-1:{ACCOUNT}:jobs",
            "State": "Enabled",
            "ScalingConfig": {"MaximumConcurrency": 2},
        }
        self.clients("lambda").list_event_source_mappings.return_value = {
            "EventSourceMappings": [mapping]
        }
        self.clients("events").describe_rule.return_value = {
            "State": "ENABLED",
            "ScheduleExpression": "rate(1 minute)",
        }
        self.clients("events").list_targets_by_rule.return_value = {
            "Targets": [
                {"Id": "target", "Arn": configurations["amb-sandbox-scheduler"]["FunctionArn"]}
            ]
        }
        packet = {
            "account": ACCOUNT,
            "region": "us-east-1",
            "snapshots": {
                "amb-sandbox-MultiAgent": {
                    "stack_id": STACK,
                    "resources": physical,
                    "role_ids": {ROLE: "AROAABC123"},
                }
            },
        }
        return packet, mapping

    def test_application_checks_real_mapping_queue_concurrency_and_scheduler(self):
        packet, mapping = self.application_fixture()
        self.assertTrue(
            live.application_controls(self.root, packet, {}, self.clients, True)[
                "application_controls_verified"
            ]
        )
        mapping["EventSourceArn"] += "other"
        with self.assertRaises(ValueError):
            live.application_controls(self.root, packet, {}, self.clients, True)
        packet, mapping = self.application_fixture()
        self.clients("lambda").get_function_concurrency.return_value = {
            "ReservedConcurrentExecutions": 20
        }
        with self.assertRaises(ValueError):
            live.application_controls(self.root, packet, {}, self.clients, True)
        packet, mapping = self.application_fixture()
        self.clients("events").list_targets_by_rule.return_value["Targets"][0]["Input"] = (
            "unreviewed"
        )
        with self.assertRaises(ValueError):
            live.application_controls(self.root, packet, {}, self.clients, True)

    def test_second_page_mapping_cannot_be_hidden(self):
        packet, mapping = self.application_fixture()
        self.clients("lambda").list_event_source_mappings.side_effect = [
            {"EventSourceMappings": [mapping], "NextMarker": "more"},
            {"EventSourceMappings": [mapping]},
        ]
        with self.assertRaises(ValueError):
            live.application_controls(self.root, packet, {}, self.clients, True)
        self.assertEqual(
            self.clients("lambda").list_event_source_mappings.call_args.kwargs["Marker"], "more"
        )

    def test_routine_boundary_update_is_rejected_even_when_document_matches(self):
        old = {
            "Resources": {
                "RuntimeBoundary": {
                    "Type": "AWS::IAM::ManagedPolicy",
                    "Properties": {"PolicyDocument": POLICY},
                }
            }
        }
        new = copy.deepcopy(old)
        new["Resources"]["RuntimeBoundary"]["Properties"]["PolicyDocument"]["Statement"].append(
            {"Effect": "Allow", "Action": ["logs:DescribeLogGroups"], "Resource": "*"}
        )
        self.write("old.json", old)
        self.write("new.json", new)
        self.write("auth.json", auth.capture_authorization(self.clients, self.resources, ACCOUNT))
        packet = {
            "account": ACCOUNT,
            "snapshots": {
                "CDKToolkit": {
                    "stack_id": STACK,
                    "template": "old.json",
                    "resources": self.resources,
                    "authorization": "auth.json",
                }
            },
        }
        plan = {"change_sets": [{"stack_name": "CDKToolkit", "template": "new.json"}]}
        self.cfn.get_template.return_value = {"TemplateBody": new}
        self.clients("iam").get_policy.return_value = {"Policy": {"DefaultVersionId": "v2"}}
        updated = new["Resources"]["RuntimeBoundary"]["Properties"]["PolicyDocument"]
        self.clients("iam").get_policy_version.return_value = {
            "PolicyVersion": {"Document": updated}
        }
        with self.assertRaises(ValueError):
            live.verify_authorization(self.root, packet, plan, self.clients, True)
        self.clients("iam").get_policy_version.return_value = {
            "PolicyVersion": {"Document": POLICY}
        }
        with self.assertRaises(ValueError):
            live.verify_authorization(self.root, packet, plan, self.clients, True)


if __name__ == "__main__":
    unittest.main()
