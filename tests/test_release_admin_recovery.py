"""Exact-scope recovery tests for an empty failed runtime stack."""

import base64
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from scripts import release_admin_recovery as recovery
from scripts import release_changes as cf
from scripts.release_packet import inventory

ACCOUNT = "619827396949"
PACKET_SOURCE = "4" * 40


class RuntimeRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)
        inputs = self.directory / "inputs"
        plans = self.directory / "plans"
        inputs.mkdir()
        plans.mkdir()
        self.package = inputs / "runtime.zip"
        self.package.write_bytes(b"reviewed-runtime")
        self.zip_sha = hashlib.sha256(self.package.read_bytes()).hexdigest()
        self.template = {
            "Resources": {
                "Runtime": {
                    "Type": "AWS::BedrockAgentCore::Runtime",
                    "Properties": {"AgentRuntimeName": recovery.RUNTIME_NAME},
                }
            }
        }
        (plans / "runtime.json").write_text(json.dumps(self.template))
        self.packet = {
            "schema": 3,
            "stage": "runtime",
            "source_revision": PACKET_SOURCE,
            "account": ACCOUNT,
            "region": "us-east-1",
            "authority": {
                "authority_mode": "local-sso",
                "source_role_arn": f"arn:aws:iam::{ACCOUNT}:role/aws-reserved/sso.amazonaws.com/admin",
                "source_role_id": "AROATEST123",
            },
            "runtime": {
                "package": "inputs/runtime.zip",
                "code_bucket": "assets-bucket",
                "code_key": f"operational-runtime/{self.zip_sha}.zip",
                "zip_sha256": self.zip_sha,
                "code_encryption": {
                    "algorithm": "aws:kms",
                    "key_arn": f"arn:aws:kms:us-east-1:{ACCOUNT}:key/00000000-0000-0000-0000-000000000000",
                    "key_manager": "AWS",
                    "bucket_key_enabled": False,
                },
            },
        }
        self.packet["files"] = inventory(self.directory)
        packet_raw = json.dumps(self.packet, sort_keys=True, separators=(",", ":")).encode()
        (self.directory / "packet.json").write_bytes(packet_raw)
        self.packet_sha = hashlib.sha256(packet_raw).hexdigest()
        self.stack_id = (
            f"arn:aws:cloudformation:us-east-1:{ACCOUNT}:stack/"
            "ambient-agent-runtime/11111111-1111-1111-1111-111111111111"
        )
        self.plan = {
            "schema": 2,
            "stage": "runtime",
            "source_revision": PACKET_SOURCE,
            "account": ACCOUNT,
            "region": "us-east-1",
            "authority": self.packet["authority"],
            "packet_sha256": self.packet_sha,
            "files": {
                "plans/runtime.json": hashlib.sha256(
                    (plans / "runtime.json").read_bytes()
                ).hexdigest()
            },
            "runtime": {
                "code_bucket": "assets-bucket",
                "code_key": f"operational-runtime/{self.zip_sha}.zip",
                "code_version": "version-1",
                "zip_sha256": self.zip_sha,
            },
            "change_sets": [
                {
                    "stack_name": recovery.STACK_NAME,
                    "stack_id": self.stack_id,
                    "change_set_name": "ambient-release-runtime-reviewed",
                    "change_set_id": (
                        f"arn:aws:cloudformation:us-east-1:{ACCOUNT}:changeSet/"
                        "ambient-release-runtime-reviewed/22222222-2222-2222-2222-222222222222"
                    ),
                    "change_type": "CREATE",
                    "parameters": [],
                    "role_arn": None,
                    "template": "plans/runtime.json",
                    "template_sha256": hashlib.sha256(
                        (plans / "runtime.json").read_bytes()
                    ).hexdigest(),
                    "changes": [
                        {
                            "Type": "Resource",
                            "ResourceChange": {
                                "Action": "Add",
                                "LogicalResourceId": "Runtime",
                                "ResourceType": "AWS::BedrockAgentCore::Runtime",
                            },
                        }
                    ],
                }
            ],
        }
        plan_raw = json.dumps(self.plan, sort_keys=True, separators=(",", ":")).encode()
        (self.directory / "plan.json").write_bytes(plan_raw)
        self.plan_sha = hashlib.sha256(plan_raw).hexdigest()

    def client_fixture(self):
        cfn, control, logs, s3 = Mock(), Mock(), Mock(), Mock()
        cfn.list_stack_resources.return_value = {
            "StackResourceSummaries": [
                {
                    "LogicalResourceId": "Runtime",
                    "ResourceType": "AWS::BedrockAgentCore::Runtime",
                    "ResourceStatus": "DELETE_COMPLETE",
                }
            ]
        }
        cfn.get_template.return_value = {"TemplateBody": self.template}
        control.list_agent_runtimes.return_value = {"agentRuntimes": []}
        control.list_workload_identities.return_value = {"workloadIdentities": []}
        logs.describe_log_groups.return_value = {"logGroups": []}
        s3.head_object.return_value = {
            "VersionId": "version-1",
            "ChecksumSHA256": base64.b64encode(bytes.fromhex(self.zip_sha)).decode(),
            "ContentLength": self.package.stat().st_size,
            "ServerSideEncryption": "aws:kms",
            "SSEKMSKeyId": self.packet["runtime"]["code_encryption"]["key_arn"],
            "BucketKeyEnabled": False,
        }
        clients = {
            "cloudformation": cfn,
            "bedrock-agentcore-control": control,
            "logs": logs,
            "s3": s3,
        }
        return (lambda service: clients[service]), cfn, control, logs, s3

    def rollback(self):
        return {
            "StackId": self.stack_id,
            "StackName": recovery.STACK_NAME,
            "StackStatus": "ROLLBACK_COMPLETE",
            "Parameters": [],
            "RoleARN": None,
        }

    def test_historical_packet_and_plan_are_exactly_bound(self):
        packet, plan = recovery.approved_failure(self.directory, self.packet_sha, self.plan_sha)
        self.assertEqual(packet["source_revision"], PACKET_SOURCE)
        self.assertEqual(plan["change_sets"][0]["stack_id"], self.stack_id)
        changed = json.loads((self.directory / "plan.json").read_text())
        changed["change_sets"][0]["changes"][0]["ResourceChange"]["Action"] = "Modify"
        (self.directory / "plan.json").write_text(json.dumps(changed))
        with self.assertRaisesRegex(ValueError, "approval mismatch"):
            recovery.approved_failure(self.directory, self.packet_sha, self.plan_sha)

    def test_residual_resource_or_service_effect_blocks_cleanup(self):
        clients, cfn, control, _, _ = self.client_fixture()
        with patch.object(cf, "stack", return_value=self.rollback()):
            cfn.list_stack_resources.return_value["StackResourceSummaries"][0][
                "PhysicalResourceId"
            ] = "runtime-id"
            with self.assertRaisesRegex(ValueError, "fully removed"):
                recovery.verify_residuals(self.directory, self.plan, clients)
            cfn.list_stack_resources.return_value["StackResourceSummaries"][0].pop(
                "PhysicalResourceId"
            )
            control.list_agent_runtimes.return_value = {
                "agentRuntimes": [{"agentRuntimeName": recovery.RUNTIME_NAME}]
            }
            with self.assertRaisesRegex(ValueError, "runtime residual"):
                recovery.verify_residuals(self.directory, self.plan, clients)

    def test_unknown_delete_ack_is_never_replayed(self):
        clients, cfn, _, _, _ = self.client_fixture()
        journal = cf.Journal(self.directory, self.packet_sha)
        token = (
            "ambient-runtime-cleanup-"
            + hashlib.sha256((self.stack_id + cf.digest(self.plan)).encode()).hexdigest()[:40]
        )
        journal.record(
            "cleanup:ambient-agent-runtime",
            stack_id=self.stack_id,
            client_token=token,
            requested=True,
        )
        report = Mock()
        with patch.object(cf, "stack", return_value=self.rollback()):
            with self.assertRaisesRegex(RuntimeError, "no blind retry"):
                recovery.cleanup(self.directory, self.packet, self.plan, clients, report)
        cfn.delete_stack.assert_not_called()

    def test_success_persists_intent_deletes_only_stack_and_preserves_asset(self):
        clients, cfn, _, _, s3 = self.client_fixture()
        report = Mock()

        def deleted(**request):
            journal = json.loads((self.directory / "transaction.json").read_text())
            retained = journal["operations"]["cleanup:ambient-agent-runtime"]
            self.assertTrue(retained["requested"])
            self.assertEqual(retained["stack_id"], request["StackName"])

        cfn.delete_stack.side_effect = deleted
        states = [
            self.rollback(),
            self.rollback(),
            {**self.rollback(), "StackStatus": "DELETE_COMPLETE"},
            None,
        ]
        with patch.object(cf, "stack", side_effect=states):
            recovery.cleanup(self.directory, self.packet, self.plan, clients, report)
        cfn.delete_stack.assert_called_once()
        self.assertEqual(cfn.delete_stack.call_args.kwargs["StackName"], self.stack_id)
        self.assertEqual(s3.head_object.call_count, 2)
        journal = json.loads((self.directory / "transaction.json").read_text())
        self.assertTrue(journal["operations"]["cleanup:ambient-agent-runtime"]["completed"])

    def test_completed_delete_ack_reconciles_without_replay(self):
        clients, cfn, _, _, s3 = self.client_fixture()
        token = (
            "ambient-runtime-cleanup-"
            + hashlib.sha256((self.stack_id + cf.digest(self.plan)).encode()).hexdigest()[:40]
        )
        journal = cf.Journal(self.directory, self.packet_sha)
        journal.record(
            "cleanup:ambient-agent-runtime",
            stack_id=self.stack_id,
            client_token=token,
            requested=True,
        )
        with patch.object(cf, "stack", side_effect=[None, None]):
            recovery.cleanup(self.directory, self.packet, self.plan, clients, Mock())
        cfn.delete_stack.assert_not_called()
        s3.head_object.assert_called_once()
        saved = json.loads((self.directory / "transaction.json").read_text())
        self.assertTrue(saved["operations"]["cleanup:ambient-agent-runtime"]["completed"])


if __name__ == "__main__":
    unittest.main()
