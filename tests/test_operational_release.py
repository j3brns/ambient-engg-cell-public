"""Release approval and reporting boundaries run without AWS or credentials."""

import contextlib
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from scripts import operational_release as release
from scripts.sandbox_reporting import OperationReport, valid_receipt

REVISION = "a" * 40
ACCOUNT = "111111111111"


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.report = self.directory / "evidence.json"
        for patcher in (
            patch.object(release, "REPORT", self.report),
            patch.dict(os.environ, {"AWS_ACCOUNT_ID": ACCOUNT}),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def cli(self, command, *extra):
        output = io.StringIO()
        args = [
            "release",
            command,
            "--stage",
            "runtime",
            "--revision",
            REVISION,
            "--directory",
            str(self.directory),
            *extra,
        ]
        with patch.object(sys, "argv", args), contextlib.redirect_stdout(output):
            code = release.main()
        self.assertNotIn("PRIVATE_PROVIDER_BODY", output.getvalue())
        return code

    def packet_and_plan(self):
        packet = dict(
            source_revision=REVISION, stage="runtime", account=ACCOUNT, region="us-east-1"
        )
        raw = json.dumps(packet).encode()
        (self.directory / "packet.json").write_bytes(raw)
        (self.directory / "template.json").write_text("reviewed template")
        plan = dict(
            schema=1,
            packet_sha256=hashlib.sha256(raw).hexdigest(),
            files={"template.json": hashlib.sha256(b"reviewed template").hexdigest()},
            **packet,
        )
        data = json.dumps(plan).encode()
        (self.directory / "plan.json").write_bytes(data)
        return packet, plan, hashlib.sha256(data).hexdigest()

    def test_empty_approval_never_loads_or_rewrites_plan(self):
        packet, _, _ = self.packet_and_plan()
        before = (self.directory / "plan.json").read_bytes()
        for digest in ("", "wrong", "a" * 64):
            with self.subTest(digest=digest), self.assertRaises(ValueError):
                release.read_plan(self.directory, packet, digest)
        self.assertEqual((self.directory / "plan.json").read_bytes(), before)

    def test_plan_must_bind_all_packet_identities(self):
        packet, plan, digest = self.packet_and_plan()
        self.assertEqual(release.read_plan(self.directory, packet, digest), plan)
        for key in ("source_revision", "stage", "account", "region"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                release.read_plan(self.directory, {**packet, key: "different"}, digest)
        (self.directory / "packet.json").write_text("changed")
        with self.assertRaises(ValueError):
            release.read_plan(self.directory, packet, digest)

    def test_changed_plan_file_is_rejected_before_cloud_reads(self):
        packet, _, digest = self.packet_and_plan()
        (self.directory / "template.json").write_text("unreviewed template")
        with self.assertRaises(ValueError):
            release.read_plan(self.directory, packet, digest)

    def test_plan_symlink_is_rejected(self):
        packet, _, digest = self.packet_and_plan()
        path = self.directory / "plan.json"
        path.rename(self.directory / "external.json")
        path.symlink_to(self.directory / "external.json")
        with self.assertRaises(ValueError):
            release.read_plan(self.directory, packet, digest)

    def test_duplicate_fields_fail_instead_of_last_value_winning(self):
        with self.assertRaises(ValueError):
            release.decode('{"account":"one","account":"two"}')

    def test_authentication_failure_retains_incomplete_report(self):
        packet, plan, _ = self.packet_and_plan()
        with (
            patch.object(release, "validate", return_value=(packet, plan)),
            patch.object(release, "clients", side_effect=RuntimeError("PRIVATE_PROVIDER_BODY")),
        ):
            self.assertEqual(self.cli("apply"), 1)
        data = json.loads(self.report.read_text())
        self.assertFalse(data["completed"])
        self.assertEqual(data["outcome"], "incomplete")
        self.assertEqual(data["phase"], "identity_check")
        self.assertNotIn("PRIVATE_PROVIDER_BODY", self.report.read_text())

    def test_bad_prepare_config_fails_before_aws_client(self):
        with (
            patch.object(release, "require_source"),
            patch.dict(
                sys.modules,
                {
                    "scripts.release_packet": SimpleNamespace(
                        prepare=Mock(), validate_config=lambda value: value
                    )
                },
            ),
            patch.dict(os.environ, {"OPERATIONAL_CONFIG_JSON": "PRIVATE_PROVIDER_BODY"}),
            patch.object(release, "clients") as clients,
        ):
            self.assertEqual(self.cli("prepare"), 1)
        clients.assert_not_called()
        self.assertFalse(json.loads(self.report.read_text())["completed"])

    def test_adapter_success_does_not_invent_operation_completion(self):
        self.assertEqual(self.cli("adapter-start", "--action", "apply"), 0)
        self.assertEqual(self.cli("adapter-finish", "--action", "apply", "--status", "success"), 0)
        data = json.loads(self.report.read_text())
        self.assertFalse(data["completed"])
        self.assertEqual(data["outcome"], "incomplete")

    def test_adapter_failure_cannot_retain_successful_release(self):
        report = OperationReport(self.report, "release-runtime-apply", REVISION, ACCOUNT)
        report.finish()
        self.assertEqual(self.cli("adapter-finish", "--action", "apply", "--status", "failure"), 0)
        self.assertFalse(json.loads(self.report.read_text())["completed"])

    def test_reporting_accepts_release_stacks_but_not_arbitrary_fields(self):
        report = OperationReport(self.report, "release-runtime-apply", REVISION, ACCOUNT)
        report.checkpoint("release_apply")
        report.stack("ambient-agent-runtime", "ambient-release-runtime-abc123")
        report.observe(stack={"StackStatus": "CREATE_IN_PROGRESS"})
        self.assertTrue(valid_receipt(report.data, "release-runtime-apply", REVISION, ACCOUNT))
        self.assertFalse(valid_receipt(report.data, "deploy", REVISION, ACCOUNT))
        report.data["credential"] = "PRIVATE_PROVIDER_BODY"
        self.assertFalse(valid_receipt(report.data, "release-runtime-apply", REVISION, ACCOUNT))

    def test_adapter_does_not_retain_malformed_private_report(self):
        self.report.write_text(json.dumps({"credential": "PRIVATE_PROVIDER_BODY"}))
        self.assertEqual(self.cli("adapter-finish", "--action", "plan"), 0)
        self.assertNotIn("PRIVATE_PROVIDER_BODY", self.report.read_text())

    def test_source_must_be_exact_and_clean(self):
        with patch.object(release.subprocess, "check_output", side_effect=[REVISION + "\n", ""]):
            release.require_source(REVISION)
        for outputs in (["b" * 40, ""], [REVISION, " M scripts/owner.py"]):
            with patch.object(release.subprocess, "check_output", side_effect=outputs):
                with self.assertRaises(ValueError):
                    release.require_source(REVISION)

    def test_failed_feature_check_retains_evidence_and_returns_nonzero(self):
        import scripts

        packet, plan, _ = self.packet_and_plan()
        cloud = SimpleNamespace(verify=Mock(return_value={"verified": True}))
        feature = SimpleNamespace(
            verify_features=Mock(return_value={"failed": True, "accepted": False})
        )
        with (
            patch.object(release, "validate", return_value=(packet, plan)),
            patch.object(release, "identity"),
            patch.object(scripts, "release_cloud", cloud, create=True),
            patch.dict(sys.modules, {"scripts.release_verify": feature}),
        ):
            self.assertEqual(self.cli("verify"), 1)
        retained = json.loads((self.directory / "operational-acceptance.json").read_text())
        self.assertTrue(retained["features"]["failed"])
        self.assertFalse(json.loads(self.report.read_text())["completed"])

    def test_requested_paid_acceptance_cannot_pass_when_skipped(self):
        import scripts

        packet, plan, _ = self.packet_and_plan()
        cloud = SimpleNamespace(verify=Mock(return_value={"verified": True}))
        feature = SimpleNamespace(
            verify_features=Mock(return_value={"failed": False, "accepted": False})
        )
        with (
            patch.object(release, "validate", return_value=(packet, plan)),
            patch.object(release, "identity"),
            patch.object(scripts, "release_cloud", cloud, create=True),
            patch.dict(sys.modules, {"scripts.release_verify": feature}),
        ):
            self.assertEqual(self.cli("verify", "--invoke-smoke"), 1)
        self.assertFalse(json.loads(self.report.read_text())["completed"])

    def test_diagnostic_failure_preserves_original_error(self):
        def fail(args, report):
            report.stack("ambient-agent-runtime", "ambient-release-runtime-abc")
            raise TimeoutError("PRIVATE_PROVIDER_BODY")

        with (
            patch.object(release, "execute", side_effect=fail),
            patch.object(release, "clients", side_effect=RuntimeError("PRIVATE_PROVIDER_BODY")),
        ):
            self.assertEqual(self.cli("apply"), 1)
        self.assertEqual(json.loads(self.report.read_text())["error_type"], "TimeoutError")

    def test_authentication_checkpoint_preserves_validated_artifact_identity(self):
        self.packet_and_plan()
        with patch.object(release, "validate", return_value=({}, None)):
            self.assertEqual(self.cli("validate", "--for-action", "plan"), 0)
        before = json.loads(self.report.read_text())["packet_sha256"]
        self.assertEqual(
            self.cli("adapter-start", "--action", "plan", "--phase", "authentication"), 0
        )
        self.assertEqual(self.cli("adapter-finish", "--action", "plan", "--status", "failure"), 0)
        data = json.loads(self.report.read_text())
        self.assertEqual(data["packet_sha256"], before)
        self.assertFalse(data["completed"])

    def test_busy_local_attempt_does_not_overwrite_active_receipt(self):
        self.report.write_text("active attempt")
        with release.release_lock():
            self.assertEqual(self.cli("apply"), 1)
        self.assertEqual(self.report.read_text(), "active attempt")

    def test_validate_never_constructs_cloud_clients(self):
        self.packet_and_plan()
        with (
            patch.object(release, "validate", return_value=({}, None)) as validate,
            patch.object(release, "clients") as clients,
        ):
            self.assertEqual(self.cli("validate", "--for-action", "plan"), 0)
        validate.assert_called_once()
        clients.assert_not_called()


if __name__ == "__main__":
    unittest.main()
