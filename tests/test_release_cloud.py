"""Operational transaction ordering and fail-closed execution contracts."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from scripts import release_change_rules as change_rules
from scripts import release_changes as cf
from scripts import release_cloud as cloud
from scripts import release_runtime as runtime


class ReleaseCloudTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.packet = {"account": "123", "stage": "runtime", "snapshots": {}, "runtime": {}}
        self.entry = {
            "stack_name": "ambient-agent-runtime",
            "stack_id": "stack-id",
            "change_set_name": "ambient-release-runtime",
            "change_set_id": "change-id",
            "change_type": "CREATE",
            "template": "desired.json",
            "parameters": [],
            "role_arn": None,
        }
        (self.directory / "desired.json").write_text(json.dumps({"Resources": {}}))
        self.plan = {"packet_sha256": "a" * 64, "change_sets": [self.entry]}
        self.journal = cf.Journal(self.directory, "a" * 64)
        self.cfn = Mock()
        admin_patch = patch.object(cloud, "require_admin_ceiling")
        admin_patch.start()
        self.addCleanup(admin_patch.stop)
        encryption_patch = patch.object(cloud.release_runtime, "verify_bucket_encryption")
        self.encryption_check = encryption_patch.start()
        self.addCleanup(encryption_patch.stop)
        self.report = Mock()

    def test_bucket_encryption_drift_blocks_apply_before_execution(self):
        self.encryption_check.side_effect = ValueError("bucket drift")
        with patch.object(cloud, "check_plan"), patch.object(cloud, "apply_change") as execute:
            with self.assertRaisesRegex(ValueError, "bucket drift"):
                cloud.apply(self.directory, self.packet, self.plan, lambda _: self.cfn, self.report)
        execute.assert_not_called()
        self.cfn.execute_change_set.assert_not_called()

    def test_intent_persisted_before_execute(self):
        def execute(**kwargs):
            retained = json.loads((self.directory / "transaction.json").read_text())
            self.assertEqual(
                retained["operations"]["execute:ambient-agent-runtime"]["token"],
                kwargs["ClientRequestToken"],
            )

        self.cfn.execute_change_set.side_effect = execute
        with (
            patch.object(cf, "inspect_change", return_value={"execution_status": "AVAILABLE"}),
            patch.object(cf, "stack", return_value={"StackStatus": "REVIEW_IN_PROGRESS"}),
            patch.object(cf, "wait_stack"),
            patch.object(cloud, "verify_stack"),
        ):
            cloud.apply_change(
                self.directory,
                self.packet,
                self.plan,
                self.entry,
                self.cfn,
                self.journal,
                self.report,
                42,
            )
        self.cfn.execute_change_set.assert_called_once()

    def test_unknown_execute_never_retried(self):
        self.journal.record("execute:ambient-agent-runtime", requested=True)
        with patch.object(cf, "inspect_change", return_value={"execution_status": "AVAILABLE"}):
            with self.assertRaisesRegex(RuntimeError, "unknown"):
                cloud.apply_change(
                    self.directory,
                    self.packet,
                    self.plan,
                    self.entry,
                    self.cfn,
                    self.journal,
                    self.report,
                    42,
                )
        self.cfn.execute_change_set.assert_not_called()

    def test_resumed_execution_requires_exact_event_token(self):
        with (
            patch.object(
                cf, "inspect_change", return_value={"execution_status": "EXECUTE_COMPLETE"}
            ),
            patch.object(cf, "execution_seen", return_value=False),
        ):
            with self.assertRaisesRegex(ValueError, "attributed"):
                cloud.apply_change(
                    self.directory,
                    self.packet,
                    self.plan,
                    self.entry,
                    self.cfn,
                    self.journal,
                    self.report,
                    42,
                )
        self.cfn.execute_change_set.assert_not_called()

    def test_resumed_execution_does_not_execute_again(self):
        with (
            patch.object(
                cf, "inspect_change", return_value={"execution_status": "EXECUTE_IN_PROGRESS"}
            ),
            patch.object(cf, "execution_seen", return_value=True),
            patch.object(cf, "wait_stack") as wait,
            patch.object(cloud, "verify_stack"),
        ):
            cloud.apply_change(
                self.directory,
                self.packet,
                self.plan,
                self.entry,
                self.cfn,
                self.journal,
                self.report,
                42,
            )
        self.cfn.execute_change_set.assert_not_called()
        self.assertEqual(wait.call_args.args[-1], 42)

    def test_all_entries_checked_before_first_mutation(self):
        self.plan["change_sets"].append({**self.entry, "stack_name": "second"})
        with (
            patch.object(cloud, "check_plan"),
            patch.object(cloud, "check_context"),
            patch.object(cloud, "preflight_change", side_effect=[None, ValueError("second drift")]),
            patch.object(cloud, "apply_change") as execute,
        ):
            with self.assertRaisesRegex(ValueError, "second drift"):
                cloud.apply(self.directory, self.packet, self.plan, lambda _: self.cfn, self.report)
        execute.assert_not_called()

    def test_noop_rechecks_live_template(self):
        self.entry["change_type"] = "NOOP"
        with patch.object(cloud, "verify_stack", side_effect=ValueError("drift")):
            with self.assertRaisesRegex(ValueError, "drift"):
                cloud.apply_change(
                    self.directory,
                    self.packet,
                    self.plan,
                    self.entry,
                    self.cfn,
                    self.journal,
                    self.report,
                    42,
                )
        self.cfn.execute_change_set.assert_not_called()

    def test_update_template_cannot_add_resource(self):
        with self.assertRaisesRegex(ValueError, "add or remove"):
            cloud.validate_template_scope(
                "amb-sandbox-MultiAgent", {"Resources": {"New": {}}}, {"Resources": {}}
            )

    def test_activation_gate_only_on_enabling(self):
        old = {
            "Resources": {
                "Mapping": {
                    "Type": "AWS::Lambda::EventSourceMapping",
                    "Properties": {"Enabled": False},
                }
            }
        }
        new = json.loads(json.dumps(old))
        new["Resources"]["Mapping"]["Properties"]["Enabled"] = True
        (self.directory / "old.json").write_text(json.dumps(old))
        (self.directory / "new.json").write_text(json.dumps(new))
        packet = {
            "snapshots": {"amb-sandbox-MultiAgent": {"template": "old.json"}},
            "templates": {"amb-sandbox-MultiAgent": "new.json"},
        }
        self.assertTrue(cloud.activation_required(self.directory, packet))
        (self.directory / "old.json").write_text(json.dumps(new))
        self.assertFalse(cloud.activation_required(self.directory, packet))

    def test_application_conditional_replacements_are_narrowly_allowed(self):
        resources = {
            "Worker": {"Type": "AWS::Lambda::Function", "Properties": {"Code": "new"}},
            "Method": {"Type": "AWS::ApiGateway::Method", "Properties": {}},
            "Policy": {"Type": "AWS::IAM::Policy", "Properties": {}},
            "Permission": {
                "Type": "AWS::Lambda::Permission",
                "Properties": {"FunctionName": {"Fn::GetAtt": ["Worker", "Arn"]}},
            },
            "Deployment": {
                "Type": "Custom::CDKBucketDeployment",
                "Properties": {"SourceObjectKeys": ["new"], "ServiceToken": "stable"},
            },
        }
        previous = {
            "Worker": {"Type": "AWS::Lambda::Function", "Properties": {"Code": "old"}},
            "Method": {"Type": "AWS::ApiGateway::Method", "Properties": {}},
            "Policy": {"Type": "AWS::IAM::Policy", "Properties": {}},
            "Permission": {
                "Type": "AWS::Lambda::Permission",
                "Properties": {"FunctionName": {"Fn::GetAtt": ["Worker", "Arn"]}},
            },
            "Deployment": {
                "Type": "Custom::CDKBucketDeployment",
                "Properties": {"SourceObjectKeys": ["old"], "ServiceToken": "stable"},
            },
        }
        permission = {
            "LogicalResourceId": "Permission",
            "Details": [
                {
                    "Evaluation": "Dynamic",
                    "CausingEntity": "Worker.Arn",
                    "Target": {"Name": "FunctionName", "RequiresRecreation": "Always"},
                }
            ],
        }
        self.assertTrue(
            change_rules.application_conditional_replacement(
                permission, resources, previous, {"Worker", "Deployment"}
            )
        )
        method = {
            "LogicalResourceId": "Method",
            "Details": [
                {
                    "Evaluation": "Dynamic",
                    "CausingEntity": "Worker.Arn",
                    "Target": {"Name": "Integration", "RequiresRecreation": "Never"},
                }
            ],
        }
        self.assertTrue(
            change_rules.application_conditional_replacement(
                method, resources, previous, {"Worker", "Deployment"}
            )
        )
        policy = {
            "LogicalResourceId": "Policy",
            "Details": [
                {
                    "Evaluation": "Dynamic",
                    "CausingEntity": "Worker.Arn",
                    "Target": {"Name": "PolicyDocument", "RequiresRecreation": "Never"},
                }
            ],
        }
        self.assertTrue(
            change_rules.application_conditional_replacement(
                policy, resources, previous, {"Worker", "Deployment"}
            )
        )
        deployment = {
            "LogicalResourceId": "Deployment",
            "Details": [
                {"Target": {"Name": "SourceObjectKeys", "RequiresRecreation": "Conditionally"}}
            ],
        }
        self.assertTrue(
            change_rules.application_conditional_replacement(
                deployment, resources, previous, {"Worker", "Deployment"}
            )
        )
        deployment["Details"][0]["Target"]["Name"] = "ServiceToken"
        self.assertFalse(
            change_rules.application_conditional_replacement(
                deployment, resources, previous, {"Worker", "Deployment"}
            )
        )

    def runtime_hardening_fixture(self):
        properties = {
            "AgentRuntimeArtifact": {
                "CodeConfiguration": {
                    "Code": {
                        "S3": {
                            "Bucket": "code-bucket",
                            "Prefix": "operational-runtime/" + "a" * 64 + ".zip",
                            "VersionId": "version-1",
                        }
                    },
                    "EntryPoint": ["app.py"],
                    "Runtime": "PYTHON_3_13",
                }
            },
            "AgentRuntimeName": "agent",
            "EnvironmentVariables": {"OTEL_SDK_DISABLED": "true"},
            "LifecycleConfiguration": {"IdleRuntimeSessionTimeout": 60, "MaxLifetime": 300},
            "NetworkConfiguration": {"NetworkMode": "PUBLIC"},
            "PlatformVersion": "V1",
            "ProtocolConfiguration": "HTTP",
            "RoleArn": "arn:aws:iam::123:role/runtime",
        }
        template = {
            "Resources": {
                "Runtime": {
                    "Type": "AWS::BedrockAgentCore::Runtime",
                    "Properties": properties,
                }
            }
        }
        (self.directory / "desired.json").write_text(json.dumps(template))
        hardening = runtime.hardening_plan(template, self.plan["packet_sha256"])
        self.plan["runtime"] = {"hardening": hardening}
        self.packet.update(account="123", region="us-east-1")
        arn = "arn:aws:bedrock-agentcore:us-east-1:123:runtime/agent-abcdefghij"
        stack = {
            "Outputs": [
                {"OutputKey": "AgentRuntimeId", "OutputValue": "agent-abcdefghij"},
                {"OutputKey": "AgentRuntimeArn", "OutputValue": arn},
            ]
        }
        live = {
            **hardening["configuration"],
            "agentRuntimeArn": arn,
            "agentRuntimeId": "agent-abcdefghij",
            "agentRuntimeName": "agent",
            "agentRuntimeVersion": "2",
            "status": "READY",
        }
        endpoint = {
            "agentRuntimeArn": arn,
            "agentRuntimeEndpointArn": arn + "/runtime-endpoint/DEFAULT",
            "name": "DEFAULT",
            "status": "READY",
            "liveVersion": "2",
            "targetVersion": "2",
        }
        return hardening, stack, live, endpoint

    def test_mmdsv2_intent_precedes_exact_update(self):
        hardening, stack, hardened, endpoint = self.runtime_hardening_fixture()
        control = Mock()
        before = {**hardened, "metadataConfiguration": None, "agentRuntimeVersion": "1"}
        control.get_agent_runtime.side_effect = [before, hardened]
        control.get_agent_runtime_endpoint.return_value = endpoint

        def update(**request):
            retained = json.loads((self.directory / "transaction.json").read_text())
            intent = retained["operations"]["harden:ambient-agent-runtime"]
            self.assertTrue(intent["requested"])
            self.assertEqual(intent["client_token"], request["clientToken"])

        control.update_agent_runtime.side_effect = update

        def clients(service):
            return self.cfn if service == "cloudformation" else control

        with patch.object(cf, "stack", return_value=stack):
            runtime.harden_runtime(
                self.directory,
                self.packet,
                self.plan,
                clients,
                self.journal,
                self.report,
                10**12,
            )
        control.update_agent_runtime.assert_called_once_with(
            agentRuntimeId="agent-abcdefghij",
            clientToken=hardening["client_token"],
            **hardening["configuration"],
        )
        self.assertTrue(self.journal.entry("harden:ambient-agent-runtime")["completed"])
        self.report.checkpoint.assert_called_with("harden_runtime")

    def test_unknown_mmdsv2_update_is_not_replayed(self):
        hardening, stack, hardened, _ = self.runtime_hardening_fixture()
        control = Mock()
        control.get_agent_runtime.return_value = {
            **hardened,
            "metadataConfiguration": None,
            "agentRuntimeVersion": "1",
        }
        self.journal.record(
            "harden:ambient-agent-runtime",
            requested=True,
            runtime_id="agent-abcdefghij",
            client_token=hardening["client_token"],
            configuration_sha256=cf.digest(hardening["configuration"]),
        )

        def clients(service):
            return self.cfn if service == "cloudformation" else control

        with patch.object(cf, "stack", return_value=stack):
            with self.assertRaisesRegex(RuntimeError, "no blind retry"):
                runtime.harden_runtime(
                    self.directory,
                    self.packet,
                    self.plan,
                    clients,
                    self.journal,
                    self.report,
                    10**12,
                )
        control.update_agent_runtime.assert_not_called()

    def test_observed_mmdsv2_update_reconciles_without_replay(self):
        hardening, stack, hardened, endpoint = self.runtime_hardening_fixture()
        control = Mock()
        control.get_agent_runtime.side_effect = [hardened, hardened]
        control.get_agent_runtime_endpoint.return_value = endpoint
        self.journal.record(
            "harden:ambient-agent-runtime",
            requested=True,
            runtime_id="agent-abcdefghij",
            client_token=hardening["client_token"],
            configuration_sha256=cf.digest(hardening["configuration"]),
        )

        def clients(service):
            return self.cfn if service == "cloudformation" else control

        with patch.object(cf, "stack", return_value=stack):
            runtime.harden_runtime(
                self.directory,
                self.packet,
                self.plan,
                clients,
                self.journal,
                self.report,
                10**12,
            )
        control.update_agent_runtime.assert_not_called()
        self.assertTrue(self.journal.entry("harden:ambient-agent-runtime")["completed"])

    def test_runtime_hardening_plan_is_exact_and_reviewable(self):
        hardening, _, _, _ = self.runtime_hardening_fixture()
        changed = json.loads(json.dumps(hardening))
        changed["configuration"]["metadataConfiguration"]["requireMMDSV2"] = False
        template = json.loads((self.directory / "desired.json").read_text())
        with self.assertRaisesRegex(ValueError, "MMDSv2 hardening"):
            runtime.validate_hardening(template, self.plan["packet_sha256"], changed)

        for platform in (None, "V2"):
            changed_template = json.loads(json.dumps(template))
            properties = changed_template["Resources"]["Runtime"]["Properties"]
            if platform is None:
                properties.pop("PlatformVersion")
            else:
                properties["PlatformVersion"] = platform
            with (
                self.subTest(platform=platform),
                self.assertRaisesRegex(ValueError, "reviewed serverless"),
            ):
                runtime.hardening_plan(changed_template, self.plan["packet_sha256"])


if __name__ == "__main__":
    unittest.main()
