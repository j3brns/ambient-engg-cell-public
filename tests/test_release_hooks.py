"""Pinned CDK capabilities and live verification ordering."""

import unittest
from unittest.mock import Mock, patch

from scripts import release_changes as cf
from scripts import release_cloud as cloud
from tests import test_release_cloud as fixtures


class CapabilityTests(unittest.TestCase):
    def test_direct_sdk_capabilities_are_named_iam_only(self):
        for name in ("amb-sandbox-MultiAgent", "CDKToolkit", "ambient-agent-runtime"):
            entry = {"stack_name": name, "capabilities": ["CAPABILITY_NAMED_IAM"]}
            cf.validate_capabilities(entry, {"Capabilities": entry["capabilities"]})
            self.assertEqual(cf.capabilities(name), entry["capabilities"])
            with self.assertRaisesRegex(ValueError, "capabilities"):
                cf.validate_capabilities(
                    entry,
                    {
                        "Capabilities": [
                            "CAPABILITY_IAM",
                            "CAPABILITY_NAMED_IAM",
                            "CAPABILITY_AUTO_EXPAND",
                        ]
                    },
                )

    def test_entry_cannot_remove_or_add_capabilities(self):
        for allowed in ([], ["CAPABILITY_NAMED_IAM", "CAPABILITY_AUTO_EXPAND"]):
            with self.assertRaisesRegex(ValueError, "capabilities"):
                cf.validate_capabilities(
                    {"stack_name": "CDKToolkit", "capabilities": allowed}, {"Capabilities": allowed}
                )

    def test_no_macros_or_nested_stacks(self):
        for value in (
            {"Transform": "macro"},
            {"Resources": {"Nested": {"Type": "AWS::CloudFormation::Stack"}}},
            {"Value": {"Fn::Transform": {"Name": "macro"}}},
        ):
            with self.assertRaisesRegex(ValueError, "transforms or nested"):
                cf.validate_expansion(value)

    def test_unique_pagination_is_bounded(self):
        client = Mock()
        client.operation.side_effect = [{"NextToken": str(i)} for i in range(1001)]
        with self.assertRaises(ValueError):
            list(cf.pages(client, "operation"))
        self.assertEqual(client.operation.call_count, 1000)


class HookTests(unittest.TestCase):
    def setUp(self):
        fixtures.ReleaseCloudTests.setUp(self)

    def test_reconcile_before_live_before_mutation(self):
        events = []
        with (
            patch.object(cloud, "check_plan"),
            patch.object(cloud, "check_context"),
            patch.object(cloud, "preflight_change"),
            patch.object(
                cloud, "reconcile_change", side_effect=lambda *a: events.append("reconcile")
            ),
            patch.object(
                cloud.release_live, "preflight", side_effect=lambda *a: events.append("live")
            ),
            patch.object(cloud, "apply_change", side_effect=lambda *a: events.append("execute")),
            patch.object(
                cloud.release_runtime,
                "harden_runtime",
                side_effect=lambda *a: events.append("harden"),
            ),
            patch.object(cloud, "verify"),
        ):
            cloud.apply(self.directory, self.packet, self.plan, lambda _: self.cfn, self.report)
        self.assertEqual(events, ["reconcile", "live", "execute", "harden"])

    def test_reconcile_waits_without_executing(self):
        with (
            patch.object(cloud, "preflight_change") as attribution,
            patch.object(
                cf, "inspect_change", return_value={"execution_status": "EXECUTE_IN_PROGRESS"}
            ),
            patch.object(cf, "wait_stack") as wait,
            patch.object(cloud, "verify_stack"),
        ):
            cloud.reconcile_change(
                self.directory,
                self.packet,
                self.plan,
                self.entry,
                self.cfn,
                self.journal,
                self.report,
                123,
            )
        attribution.assert_called_once()
        self.assertEqual(wait.call_args.args[-1], 123)
        self.cfn.execute_change_set.assert_not_called()

    def test_live_preflight_failure_blocks_execution(self):
        with (
            patch.object(cloud, "check_plan"),
            patch.object(cloud, "check_context"),
            patch.object(cloud, "preflight_change"),
            patch.object(cloud, "reconcile_change"),
            patch.object(cloud.release_live, "preflight", side_effect=ValueError("live drift")),
            patch.object(cloud, "apply_change") as execute,
        ):
            with self.assertRaisesRegex(ValueError, "live drift"):
                cloud.apply(self.directory, self.packet, self.plan, lambda _: self.cfn, self.report)
        execute.assert_not_called()

    def test_failed_stack_execution_never_attempts_runtime_hardening(self):
        with (
            patch.object(cloud, "check_plan"),
            patch.object(cloud, "check_context"),
            patch.object(cloud, "preflight_change"),
            patch.object(cloud, "reconcile_change"),
            patch.object(cloud.release_live, "preflight"),
            patch.object(cloud, "apply_change", side_effect=RuntimeError("stack failed")),
            patch.object(cloud.release_runtime, "harden_runtime") as harden,
        ):
            with self.assertRaisesRegex(RuntimeError, "stack failed"):
                cloud.apply(self.directory, self.packet, self.plan, lambda _: self.cfn, self.report)
        harden.assert_not_called()

    def test_final_verify_calls_actual_live_owner(self):
        with (
            patch.object(cloud, "check_plan"),
            patch.object(cf, "role_ids_match"),
            patch.object(
                cloud,
                "verify_stack",
                return_value={"StackId": "stack-id", "StackStatus": "CREATE_COMPLETE"},
            ),
            patch.object(cloud.release_live, "verify", return_value={"actual": True}) as live,
        ):
            result = cloud.verify(
                self.directory, self.packet, self.plan, lambda _: self.cfn, self.report
            )
        live.assert_called_once()
        self.assertEqual(result["live"], {"actual": True})
