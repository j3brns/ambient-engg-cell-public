"""Offline protection of reviewed assets and exact sandbox teardown."""

import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location(
    "sandbox", Path(__file__).parents[1] / "scripts/sandbox_delivery.py"
)
sandbox = importlib.util.module_from_spec(spec)
with patch.dict(os.environ, {"AWS_ACCOUNT_ID": "111111111111"}):
    spec.loader.exec_module(sandbox)
REVISION = "a" * 40


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.report = sandbox.OperationReport(
            Path(temporary.name) / "report.json", "deploy", REVISION, sandbox.ACCOUNT
        )
        account = sandbox.ACCOUNT
        env = patch.dict(
            os.environ,
            {
                "APPLICATION_PERMISSIONS_BOUNDARY_ARN": f"arn:aws:iam::{account}:policy/rehearsal-boundary",
                "CDK_DEPLOY_ROLE_ARN": f"arn:aws:iam::{account}:role/deployment-fixture",
                "CDK_EXECUTION_ROLE_ARN": f"arn:aws:iam::{account}:role/cdk-hnb659fds-cfn-exec-role-{account}-us-east-1",
            },
        )
        env.start()
        self.addCleanup(env.stop)

    def test_destroy_rejects_missing_confirmation_before_reads(self):
        cfn = Mock()
        with self.assertRaises(ValueError):
            sandbox.destroy(cfn, "yes", self.report)
        cfn.describe_stacks.assert_not_called()

    def test_destroy_order_and_immutable_ids(self):
        cfn = Mock()
        execution_role = f"arn:aws:iam::{sandbox.ACCOUNT}:role/cdk-hnb659fds-cfn-exec-role-{sandbox.ACCOUNT}-{sandbox.REGION}"
        stacks = [
            {"StackId": f"id-{name}", "RoleARN": execution_role}
            for name in reversed(sandbox.STACKS)
        ]
        with (
            patch.object(sandbox, "existing", side_effect=stacks),
            patch.object(sandbox, "wait_for_stack") as waiter,
        ):
            sandbox.destroy(cfn, f"DELETE amb-sandbox {sandbox.ACCOUNT}", self.report)
        self.assertEqual(
            [call.kwargs["StackName"] for call in cfn.delete_stack.call_args_list],
            [stack["StackId"] for stack in stacks],
        )
        self.assertEqual(waiter.call_count, 2)

    def test_destroy_wait_failure_never_deletes_base(self):
        cfn = Mock()

        execution_role = f"arn:aws:iam::{sandbox.ACCOUNT}:role/cdk-hnb659fds-cfn-exec-role-{sandbox.ACCOUNT}-{sandbox.REGION}"
        with patch.object(
            sandbox, "existing", return_value={"StackId": "platform", "RoleARN": execution_role}
        ):
            with (
                patch.object(sandbox, "wait_for_stack", side_effect=RuntimeError("timeout")),
                self.assertRaises(RuntimeError),
            ):
                sandbox.destroy(cfn, f"DELETE amb-sandbox {sandbox.ACCOUNT}", self.report)
        self.assertEqual(cfn.delete_stack.call_count, 1)

    def test_existing_stacks_prevent_deploy(self):
        cfn = Mock()
        with (
            patch.object(sandbox, "existing", return_value={"StackId": "existing"}),
        ):
            with patch.object(sandbox, "run") as run, self.assertRaises(ValueError):
                sandbox.deploy(cfn, self.report)
            run.assert_not_called()

    def test_destroy_partial_provisioning_and_repeat(self):
        cfn = Mock()
        role = f"arn:aws:iam::{sandbox.ACCOUNT}:role/cdk-hnb659fds-cfn-exec-role-{sandbox.ACCOUNT}-{sandbox.REGION}"
        with (
            patch.object(
                sandbox, "existing", side_effect=[None, {"StackId": "base", "RoleARN": role}]
            ),
            patch.object(sandbox, "wait_for_stack"),
        ):
            sandbox.destroy(cfn, f"DELETE amb-sandbox {sandbox.ACCOUNT}", self.report)
        cfn.delete_stack.assert_called_once_with(StackName="base")
        cfn.reset_mock()
        with patch.object(sandbox, "existing", return_value=None):
            sandbox.destroy(cfn, f"DELETE amb-sandbox {sandbox.ACCOUNT}", self.report)
        cfn.delete_stack.assert_not_called()

    def test_racing_existing_stack_is_never_executed(self):
        deployment = Mock()
        deployment.describe_change_set.return_value = {
            "StackId": "immutable",
            "ChangeSetId": "change",
            "Status": "CREATE_COMPLETE",
        }
        deployment.describe_stacks.return_value = {"Stacks": [{"StackStatus": "UPDATE_COMPLETE"}]}
        sts = Mock()
        sts.assume_role.return_value = {
            "Credentials": {
                "AccessKeyId": "test",
                "SecretAccessKey": "test",
                "SessionToken": "test",
            }
        }
        with patch.object(sandbox, "existing", return_value=None):
            with (
                patch.object(sandbox, "client", return_value=sts),
                patch.object(sandbox, "run"),
                patch.object(sandbox, "wait_for_stack"),
            ):
                with patch.dict(
                    "sys.modules",
                    {
                        "boto3": SimpleNamespace(client=lambda *a, **k: deployment),
                        "botocore.config": SimpleNamespace(Config=Mock()),
                    },
                ):
                    with self.assertRaises(ValueError):
                        sandbox.deploy(Mock(), self.report)
        deployment.execute_change_set.assert_not_called()

    def test_new_stack_reservations_execute_in_order(self):
        deployment = Mock()
        deployment.describe_change_set.side_effect = [
            {"StackId": "base-id", "ChangeSetId": "base-change", "Status": "CREATE_COMPLETE"},
            {
                "StackId": "platform-id",
                "ChangeSetId": "platform-change",
                "Status": "CREATE_COMPLETE",
            },
        ]
        deployment.describe_stacks.return_value = {
            "Stacks": [{"StackStatus": "REVIEW_IN_PROGRESS"}]
        }
        sts = Mock()
        sts.assume_role.return_value = {
            "Credentials": {
                "AccessKeyId": "test",
                "SecretAccessKey": "test",
                "SessionToken": "test",
            }
        }
        with patch.object(sandbox, "existing", return_value=None):
            with (
                patch.object(sandbox, "client", return_value=sts),
                patch.object(sandbox, "run"),
                patch.object(sandbox, "wait_for_stack"),
            ):
                with patch.dict(
                    "sys.modules",
                    {
                        "boto3": SimpleNamespace(client=lambda *a, **k: deployment),
                        "botocore.config": SimpleNamespace(Config=Mock()),
                    },
                ):
                    sandbox.deploy(Mock(), self.report)
        self.assertEqual(
            [call.kwargs["StackName"] for call in deployment.execute_change_set.call_args_list],
            ["base-id", "platform-id"],
        )

    def test_poll_deadline_stops_without_another_request(self):
        cfn = Mock()
        with patch.object(sandbox.time, "monotonic", return_value=101):
            with self.assertRaises(TimeoutError):
                sandbox.wait_for_stack(cfn, "id", "DELETE_COMPLETE", 100, self.report)
        cfn.describe_stacks.assert_not_called()

    def test_poll_terminal_failure_is_not_success(self):
        with patch.object(sandbox, "existing", return_value={"StackStatus": "DELETE_FAILED"}):
            with self.assertRaises(RuntimeError):
                sandbox.wait_for_stack(
                    Mock(), "id", "DELETE_COMPLETE", sandbox.time.monotonic() + 30, self.report
                )

    def test_module_cli_help_runs_from_repository_without_path_shims(self):
        result = subprocess.run(
            [sys.executable, "-m", "scripts.sandbox_delivery", "--help"],
            cwd=Path(__file__).parents[1],
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("prepare", result.stdout)

    def test_preparation_subprocesses_cannot_inherit_aws_credentials(self):
        with patch.dict(
            os.environ,
            {
                "AWS_ACCESS_KEY_ID": "sensitive",
                "AWS_ROLE_ARN": "role",
                "AWS_WEB_IDENTITY_TOKEN_FILE": "/token",
            },
        ):
            with patch.object(sandbox, "run") as run:
                sandbox.offline_run(["example"])
        environment = run.call_args.kwargs["env"]
        for name in ("AWS_ACCESS_KEY_ID", "AWS_ROLE_ARN", "AWS_WEB_IDENTITY_TOKEN_FILE"):
            self.assertNotIn(name, environment)
        self.assertEqual(environment["AWS_EC2_METADATA_DISABLED"], "true")
        self.assertEqual(environment["AWS_ENDPOINT_URL"], "http://127.0.0.1:9")
