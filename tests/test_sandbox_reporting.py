"""Retained diagnostics exercise actual operation failure boundaries without AWS."""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from scripts import sandbox_delivery as sandbox
from scripts.sandbox_reporting import OperationReport

REVISION = "a" * 40
ACCOUNT = "111111111111"
STACK_ID = f"arn:aws:cloudformation:us-east-1:{ACCOUNT}:stack/amb-sandbox/reservation"
CHANGE_ID = f"arn:aws:cloudformation:us-east-1:{ACCOUNT}:changeSet/ambient-create-abc/change"


class ReportingTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.path = self.root / "dist/verification/sandbox-operation.json"
        self.report = OperationReport(self.path, "deploy", REVISION, ACCOUNT)
        environment = patch.dict(
            os.environ,
            {
                "APPLICATION_PERMISSIONS_BOUNDARY_ARN": f"arn:aws:iam::{ACCOUNT}:policy/boundary",
                "CDK_DEPLOY_ROLE_ARN": f"arn:aws:iam::{ACCOUNT}:role/deploy",
                "CDK_EXECUTION_ROLE_ARN": f"arn:aws:iam::{ACCOUNT}:role/execute",
            },
        )
        environment.start()
        self.addCleanup(environment.stop)
        for name, value in (
            ("ROOT", self.root),
            ("ACCOUNT", ACCOUNT),
            ("ASSEMBLY", self.root / "assembly"),
        ):
            patcher = patch.object(sandbox, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def retained(self):
        return json.loads(self.path.read_text())

    def cli(self, action, execute=None):
        with contextlib.ExitStack() as stack:
            stack.enter_context(
                patch.object(sys, "argv", ["delivery", action, "--revision", REVISION])
            )
            stack.enter_context(patch("builtins.print"))
            if execute:
                stack.enter_context(patch.object(sandbox, "execute", side_effect=execute))
            return sandbox.main()

    def test_preparation_failure_retains_phase_and_identity_without_payload(self):
        (self.root / "infrastructure").mkdir()
        with (
            patch.dict(
                os.environ,
                {
                    "BOOTSTRAP_DEPLOY_CALLER_ARN": f"arn:aws:iam::{ACCOUNT}:role/caller",
                    "APPLICATION_PERMISSIONS_BOUNDARY_ARN": f"arn:aws:iam::{ACCOUNT}:policy/boundary",
                    "SANDBOX_TEST_EMAIL": "private@example.invalid",
                },
            ),
            patch.object(
                sandbox,
                "offline_run",
                side_effect=subprocess.CalledProcessError(1, "SECRET", output="SECRET"),
            ),
        ):
            self.assertEqual(self.cli("prepare"), 1)
        data = self.retained()
        self.assertFalse(data["completed"])
        self.assertEqual(data["phase"], "frontend_dependencies")
        self.assertEqual(data["source_revision"], REVISION)
        self.assertEqual(data["error_type"], "CalledProcessError")
        self.assertNotIn("SECRET", self.path.read_text())
        self.assertNotIn("private@", self.path.read_text())
        self.assertFalse((self.root / "infrastructure/config.yml").exists())
        self.assertTrue(data["finished_at"].endswith("Z"))

    def test_failed_change_set_preparation_recovers_ids_without_executing(self):
        deployment = Mock()
        deployment.describe_stacks.return_value = {
            "Stacks": [
                {
                    "StackId": STACK_ID,
                    "StackStatus": "REVIEW_IN_PROGRESS",
                    "StackStatusReason": "SECRET",
                }
            ]
        }
        deployment.describe_change_set.return_value = {
            "StackId": STACK_ID,
            "ChangeSetId": CHANGE_ID,
            "Status": "FAILED",
            "StatusReason": "SECRET",
        }
        sts = Mock()
        sts.assume_role.return_value = {
            "Credentials": {
                "AccessKeyId": "SECRET",
                "SecretAccessKey": "SECRET",
                "SessionToken": "SECRET",
            }
        }
        error = subprocess.CalledProcessError(1, "SECRET")
        with (
            patch.object(sandbox, "existing", return_value=None),
            patch.object(sandbox, "client", return_value=sts),
            patch.object(sandbox, "run", side_effect=error),
            patch.object(sandbox, "role", return_value="reviewed-role"),
            patch.dict(
                sys.modules,
                {
                    "boto3": SimpleNamespace(client=lambda *a, **k: deployment),
                    "botocore.config": SimpleNamespace(Config=Mock()),
                },
            ),
        ):
            with self.assertRaises(subprocess.CalledProcessError) as caught:
                sandbox.deploy(Mock(), self.report)
        self.assertIs(caught.exception, error)
        self.report.finish(error)
        data = self.retained()
        observed = data["stacks"][-1]
        self.assertEqual(observed["stack_id"], STACK_ID)
        self.assertEqual(observed["change_set_id"], CHANGE_ID)
        self.assertEqual(observed["change_set_state"], "FAILED")
        self.assertEqual(len(observed["diagnostics"]), 2)
        self.assertEqual(data["phase"], "prepare_change_set")
        self.assertNotIn("SECRET", self.path.read_text())
        deployment.execute_change_set.assert_not_called()

    def test_create_and_delete_terminal_failures_retain_last_state(self):
        for goal, state in (
            ("CREATE_COMPLETE", "CREATE_FAILED"),
            ("DELETE_COMPLETE", "DELETE_FAILED"),
        ):
            self.report.stack("amb-sandbox")
            with patch.object(
                sandbox, "existing", return_value={"StackId": STACK_ID, "StackStatus": state}
            ):
                with self.assertRaises(RuntimeError) as caught:
                    sandbox.wait_for_stack(
                        Mock(), STACK_ID, goal, sandbox.time.monotonic() + 30, self.report
                    )
            self.report.finish(caught.exception)
            self.assertEqual(self.retained()["stacks"][-1]["last_observed_state"], state)
            self.assertEqual(self.retained()["outcome"], "failed")

    def test_timeout_leaves_unknown_outcome_incomplete(self):
        self.report.stack("amb-sandbox")
        with patch.object(sandbox.time, "monotonic", return_value=101):
            with self.assertRaises(TimeoutError) as caught:
                sandbox.wait_for_stack(Mock(), STACK_ID, "CREATE_COMPLETE", 100, self.report)
        self.report.finish(caught.exception)
        self.assertEqual(self.retained()["outcome"], "incomplete")
        self.assertEqual(self.retained()["error_type"], "TimeoutError")

    def test_delete_diagnostic_failure_preserves_original_and_stops_base(self):
        cfn = Mock()
        original = RuntimeError("SECRET original")
        cfn.delete_stack.side_effect = original
        cfn.describe_stacks.side_effect = ValueError("SECRET diagnostics")
        with (
            patch.object(sandbox, "role", return_value="reviewed-role"),
            patch.object(
                sandbox, "existing", return_value={"StackId": STACK_ID, "RoleARN": "reviewed-role"}
            ),
        ):
            with self.assertRaises(RuntimeError) as caught:
                sandbox.destroy(cfn, f"DELETE amb-sandbox {ACCOUNT}", self.report)
        self.assertIs(caught.exception, original)
        self.report.finish(original)
        self.assertEqual(cfn.delete_stack.call_count, 1)
        data = self.retained()
        self.assertEqual(data["error_type"], "RuntimeError")
        self.assertEqual(data["stacks"][0]["diagnostics"][0]["result"], "unavailable")
        self.assertNotIn("SECRET", self.path.read_text())

    def test_verify_success_cannot_overwrite_pending_deployment(self):
        with patch.object(sandbox, "verify"):
            self.assertEqual(self.cli("verify"), 0)
        self.assertFalse(self.retained()["completed"])
        verification = json.loads((self.path.parent / "sandbox-verify.json").read_text())
        self.assertTrue(verification["completed"])
        self.assertEqual(verification["action"], "verify")

    def test_checkpoint_exists_before_effect_and_digest_is_retained(self):
        sandbox.ASSEMBLY.mkdir()
        (sandbox.ASSEMBLY / "review.json").write_text('{"source_revision":"' + REVISION + '"}')
        self.report.assembly(sandbox.ASSEMBLY)
        self.report.checkpoint("prepare_change_set")
        data = self.retained()
        self.assertEqual(len(data["assembly_sha256"]), 64)
        self.assertFalse(data["completed"])
        self.assertEqual(data["phase"], data["checkpoints"][-1]["phase"])

    def test_diagnostics_use_captured_ids_and_storage_error_cannot_replace_failure(self):
        self.report.stack("amb-sandbox", "ambient-create-original")
        self.report.observe(stack={"StackId": STACK_ID}, change={"ChangeSetId": CHANGE_ID})
        cfn = Mock()
        cfn.describe_stacks.return_value = {"Stacks": [{"StackStatus": "CREATE_FAILED"}]}
        cfn.describe_change_set.return_value = {"Status": "FAILED"}
        with patch.object(self.report, "write", side_effect=OSError("private storage details")):
            self.report.diagnostics(cfn)
        cfn.describe_stacks.assert_called_once_with(StackName=STACK_ID)
        cfn.describe_change_set.assert_called_once_with(StackName=STACK_ID, ChangeSetName=CHANGE_ID)

    def test_absent_delete_observation_is_explicit(self):
        self.report.stack("amb-sandbox")
        with patch.object(sandbox, "existing", return_value=None):
            sandbox.wait_for_stack(
                Mock(), STACK_ID, "DELETE_COMPLETE", sandbox.time.monotonic() + 30, self.report
            )
        self.assertEqual(self.retained()["stacks"][0]["last_observed_state"], "ABSENT")

    def test_adapter_finish_replaces_malformed_receipt_with_incomplete_result(self):
        from scripts import sandbox_reporting

        self.path.write_text("SECRET invalid json")
        with (
            patch.object(sandbox_reporting, "ROOT", self.root),
            patch.object(
                sys,
                "argv",
                [
                    "reporting",
                    "finish",
                    "--action",
                    "deploy",
                    "--revision",
                    REVISION,
                    "--status",
                    "failed",
                ],
            ),
        ):
            self.assertEqual(sandbox_reporting.main(), 0)
        self.assertFalse(self.retained()["completed"])
        self.assertEqual(self.retained()["adapter_status"], "failed")
        self.assertNotIn("SECRET", self.path.read_text())

    def adapter_finish(self):
        from scripts import sandbox_reporting

        with (
            patch.object(sandbox_reporting, "ROOT", self.root),
            patch.dict(os.environ, {"AWS_ACCOUNT_ID": ACCOUNT}),
            patch.object(
                sys,
                "argv",
                [
                    "reporting",
                    "finish",
                    "--action",
                    "deploy",
                    "--revision",
                    REVISION,
                    "--status",
                    "failed",
                ],
            ),
        ):
            return sandbox_reporting.main()

    def test_matching_identity_cannot_preserve_unknown_provider_payload(self):
        for nested in (False, True):
            with self.subTest(nested=nested):
                data = self.report.data.copy()
                if nested:
                    data["stacks"] = [
                        {
                            "stack_name": "amb-sandbox",
                            "last_observed_state": "CREATE_FAILED",
                            "raw_provider_payload": "SECRET",
                        }
                    ]
                else:
                    data["raw_provider_payload"] = "SECRET"
                self.path.write_text(json.dumps(data))
                self.assertEqual(self.adapter_finish(), 0)
                self.assertFalse(self.retained()["completed"])
                self.assertEqual(self.retained()["outcome"], "incomplete")
                self.assertNotIn("SECRET", self.path.read_text())

    def test_valid_adapter_receipt_preserves_bounded_failed_observation(self):
        self.report.checkpoint("wait_create")
        self.report.stack("amb-sandbox", "ambient-create-" + "b" * 32)
        self.report.observe(stack={"StackId": STACK_ID, "StackStatus": "CREATE_FAILED"})
        self.report.finish(RuntimeError("SECRET"))
        self.assertEqual(self.adapter_finish(), 0)
        self.assertEqual(self.retained()["outcome"], "failed")
        self.assertEqual(self.retained()["stacks"][0]["stack_id"], STACK_ID)
        self.assertEqual(self.retained()["phase"], "wait_create")

    def test_delivery_storage_failure_never_prints_original_exception_chain(self):
        original = OperationReport.write

        def fail_on_finish(report):
            if "finished_at" in report.data:
                raise OSError("SECRET storage details")
            original(report)

        for failure in (RuntimeError("SECRET provider details"), None):
            with self.subTest(failure=type(failure).__name__):
                output, errors = io.StringIO(), io.StringIO()
                with (
                    patch.object(sys, "argv", ["delivery", "deploy", "--revision", REVISION]),
                    patch.object(sandbox, "execute", side_effect=failure),
                    patch.object(OperationReport, "write", fail_on_finish),
                    contextlib.redirect_stdout(output),
                    contextlib.redirect_stderr(errors),
                ):
                    self.assertEqual(sandbox.main(), 1)
                summary = json.loads(output.getvalue())
                self.assertTrue(summary["reporting_error"])
                self.assertFalse(summary["completed"])
                if failure:
                    self.assertEqual(summary["error_type"], "RuntimeError")
                self.assertNotIn("SECRET", output.getvalue() + errors.getvalue())
                self.assertFalse(self.retained()["completed"])

    def test_initial_report_storage_failure_is_safe_in_both_entry_points(self):
        from scripts import sandbox_reporting

        for module, argv in (
            (sandbox, ["delivery", "deploy", "--revision", REVISION]),
            (
                sandbox_reporting,
                ["reporting", "start", "--action", "deploy", "--revision", REVISION],
            ),
        ):
            with self.subTest(module=module.__name__):
                output, errors = io.StringIO(), io.StringIO()
                with (
                    patch.object(sys, "argv", argv),
                    patch.object(OperationReport, "write", side_effect=OSError("SECRET storage")),
                    contextlib.redirect_stdout(output),
                    contextlib.redirect_stderr(errors),
                ):
                    self.assertEqual(module.main(), 1)
                self.assertTrue(json.loads(output.getvalue())["reporting_error"])
                self.assertNotIn("SECRET", output.getvalue() + errors.getvalue())
