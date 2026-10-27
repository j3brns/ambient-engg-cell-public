"""Operational transaction ordering and fail-closed execution contracts."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from scripts import release_changes as cf
from scripts import release_cloud as cloud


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
        encryption_patch = patch.object(cloud, "verify_bucket_encryption")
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


if __name__ == "__main__":
    unittest.main()
