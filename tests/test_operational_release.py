"""Release approval and reporting boundaries run without AWS or credentials."""

import contextlib
import hashlib
import io
import json
import os
import sys
import tempfile
import tomllib
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from scripts import operational_release as release
from scripts.sandbox_reporting import OperationReport, valid_receipt

REVISION = "a" * 40
ACCOUNT = "111111111111"
AUTHORITY = {
    "authority_mode": "local-sso",
    "source_role_arn": f"arn:aws:iam::{ACCOUNT}:role/aws-reserved/sso.amazonaws.com/AWSReservedSSO_Admin_1234567890abcdef",
    "source_role_id": "AROASOURCE123",
}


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
            source_revision=REVISION,
            stage="runtime",
            account=ACCOUNT,
            region="us-east-1",
            authority=AUTHORITY,
        )
        raw = json.dumps(packet).encode()
        (self.directory / "packet.json").write_bytes(raw)
        (self.directory / "template.json").write_text("reviewed template")
        plan = dict(
            schema=2,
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
            patch.object(
                release, "authenticate", side_effect=RuntimeError("PRIVATE_PROVIDER_BODY")
            ),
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
            patch.object(release, "authenticate"),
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
            patch.object(release, "authenticate"),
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

    def test_source_authority_drift_is_rejected_without_aws(self):
        from scripts import release_settings

        with (
            patch.object(
                release_settings, "authority_binding", return_value=AUTHORITY, create=True
            ),
            patch.object(release, "sdk_client") as sdk,
        ):
            with self.assertRaisesRegex(ValueError, "authority differs"):
                release.source_authority(
                    ACCOUNT, {"authority": {**AUTHORITY, "source_role_id": "AROAREPLACED"}}
                )
        sdk.assert_not_called()

    def test_invalid_plan_approval_never_authenticates(self):
        from scripts import release_packet

        packet, _, _ = self.packet_and_plan()
        with (
            patch.object(release, "require_source"),
            patch.object(release_packet, "verify_packet", return_value=packet),
            patch.object(release, "authenticate") as authenticate,
        ):
            self.assertEqual(self.cli("apply", "--approved-plan-sha256", "b" * 64), 1)
        authenticate.assert_not_called()

    def test_configured_endpoint_override_is_disabled_before_client_creation(self):
        config_factory = Mock(return_value=object())
        session = Mock()

        def client(service, **kwargs):
            session._session.set_default_client_config.assert_called_once_with(kwargs["config"])
            self.assertTrue(config_factory.call_args.kwargs["ignore_configured_endpoint_urls"])
            return "bounded-client"

        session.client.side_effect = client
        with (
            patch.dict(
                os.environ,
                {
                    "AWS_ENDPOINT_URL": "https://untrusted.invalid",
                    "AWS_ENDPOINT_URL_STS": "https://untrusted.invalid",
                },
            ),
            patch.dict(sys.modules, {"botocore.config": SimpleNamespace(Config=config_factory)}),
        ):
            self.assertEqual(release.sdk_client(session, "sts"), "bounded-client")
        self.assertEqual(config_factory.call_args.kwargs["region_name"], "us-east-1")


class SessionTests(unittest.TestCase):
    def setUp(self):
        ReleaseTests.setUp(self)
        self.source, self.scoped = Mock(), Mock()
        self.source_sts, self.target_sts, self.iam = Mock(), Mock(), Mock()
        self.source.client.side_effect = lambda service: {"sts": self.source_sts, "iam": self.iam}[
            service
        ]
        self.scoped.client.return_value = self.target_sts
        self.source_name = AUTHORITY["source_role_arn"].rsplit("/", 1)[-1]
        self.source_sts.get_caller_identity.return_value = {
            "Account": ACCOUNT,
            "Arn": f"arn:aws:sts::{ACCOUNT}:assumed-role/{self.source_name}/operator",
            "UserId": "AROASOURCE123:operator",
        }
        self.target = f"arn:aws:iam::{ACCOUNT}:role/ambient-release/ambient-release-apply"
        self.target_sts.get_caller_identity.return_value = {
            "Account": ACCOUNT,
            "Arn": f"arn:aws:sts::{ACCOUNT}:assumed-role/ambient-release-apply/ambient-local-apply",
            "UserId": "AROATARGET123:ambient-local-apply",
        }
        self.iam.get_role.return_value = {
            "Role": {"Arn": AUTHORITY["source_role_arn"], "RoleId": AUTHORITY["source_role_id"]}
        }
        self.credentials = {
            "AccessKeyId": "PRIVATE_KEY",
            "SecretAccessKey": "PRIVATE_SECRET",
            "SessionToken": "PRIVATE_TOKEN",
            "Expiration": datetime.now(UTC) + timedelta(hours=1),
        }
        self.source_sts.assume_role.return_value = {"Credentials": self.credentials}
        self.session_factory = Mock(side_effect=[self.source, self.scoped])
        self.packet = {
            "authority": AUTHORITY,
            "snapshots": {
                "ambient-release-commissioning": {"role_ids": {self.target: "AROATARGET123"}}
            },
        }
        for patcher in (
            patch.dict(sys.modules, {"boto3": SimpleNamespace(Session=self.session_factory)}),
            patch.object(
                release, "sdk_client", side_effect=lambda session, service: session.client(service)
            ),
            patch.object(release, "source_authority", return_value=AUTHORITY),
            patch.object(release, "_SESSION", None),
            patch.object(release, "_SESSION_EXPIRY", None),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_platform_extra_installs_aws_login_provider_dependency(self):
        project = tomllib.loads((Path(__file__).parents[1] / "pyproject.toml").read_text())
        self.assertIn(
            "botocore[crt]==1.43.118", project["project"]["optional-dependencies"]["platform"]
        )

    def authenticate(self):
        release.authenticate(ACCOUNT, "apply", "ambient", self.packet)

    def test_only_verified_action_session_supplies_clients(self):
        self.authenticate()
        self.source_sts.assume_role.assert_called_once_with(
            RoleArn=self.target, RoleSessionName="ambient-local-apply", DurationSeconds=3600
        )
        self.session_factory.assert_any_call(profile_name="ambient", region_name="us-east-1")
        self.assertIs(release.clients("s3"), self.target_sts)
        self.scoped.client.assert_called_with("s3")
        self.assertEqual(
            [call.args[0] for call in self.source.client.call_args_list], ["sts", "iam"]
        )

    def test_source_wrong_account_role_or_id_cannot_assume(self):
        identity = self.source_sts.get_caller_identity.return_value
        for field, wrong in (
            ("Account", "999999999999"),
            ("Arn", f"arn:aws:sts::{ACCOUNT}:assumed-role/other/operator"),
            ("UserId", "AROAREPLACED:operator"),
        ):
            original = identity[field]
            identity[field] = wrong
            with self.assertRaises(ValueError):
                self.authenticate()
            identity[field] = original
            self.session_factory.side_effect = [self.source, self.scoped]
        self.source_sts.assume_role.assert_not_called()

    def test_recreated_source_iam_role_cannot_assume(self):
        self.iam.get_role.return_value["Role"]["RoleId"] = "AROAREPLACED"
        with self.assertRaises(ValueError):
            self.authenticate()
        self.source_sts.assume_role.assert_not_called()

    def test_wrong_target_identity_has_no_fallback(self):
        self.target_sts.get_caller_identity.return_value["UserId"] = "AROAREPLACED:session"
        with self.assertRaises(ValueError):
            self.authenticate()
        with self.assertRaisesRegex(RuntimeError, "No verified"):
            release.clients("cloudformation")
        self.assertIsNone(release._SESSION)

    def test_wrong_target_account_and_role_are_rejected(self):
        for key, value in (
            ("Account", "999999999999"),
            ("Arn", f"arn:aws:sts::{ACCOUNT}:assumed-role/AdministratorAccess/session"),
        ):
            identity = self.target_sts.get_caller_identity.return_value
            old = identity[key]
            identity[key] = value
            self.session_factory.side_effect = [self.source, self.scoped]
            with self.assertRaises(ValueError):
                self.authenticate()
            identity[key] = old
            self.assertIsNone(release._SESSION)

    def test_missing_credentials_never_construct_default_session(self):
        self.credentials["SessionToken"] = None
        with self.assertRaisesRegex(ValueError, "complete temporary"):
            self.authenticate()
        self.assertEqual(self.session_factory.call_count, 1)
        self.assertIsNone(release._SESSION)

    def test_expired_session_never_constructed_or_refreshed(self):
        self.credentials["Expiration"] = datetime.now(UTC) - timedelta(seconds=1)
        with self.assertRaisesRegex(ValueError, "expired"):
            self.authenticate()
        self.assertEqual(self.session_factory.call_count, 1)
        with self.assertRaises(RuntimeError):
            release.clients("sts")

    def test_prepare_resolves_target_role_id_before_assumption(self):
        target = f"arn:aws:iam::{ACCOUNT}:role/ambient-release/ambient-release-prepare"
        self.iam.get_role.side_effect = [
            {"Role": {"Arn": AUTHORITY["source_role_arn"], "RoleId": AUTHORITY["source_role_id"]}},
            {"Role": {"Arn": target, "RoleId": "AROATARGET123"}},
        ]
        self.target_sts.get_caller_identity.return_value["Arn"] = (
            f"arn:aws:sts::{ACCOUNT}:assumed-role/ambient-release-prepare/session"
        )
        release.authenticate(ACCOUNT, "prepare", "ambient")
        self.iam.get_role.assert_called_with(RoleName="ambient-release-prepare")
        self.assertEqual(self.source_sts.assume_role.call_args.kwargs["RoleArn"], target)

    def test_rejected_approval_never_constructs_session(self):
        with patch.object(release, "validate", side_effect=ValueError("approval rejected")):
            self.assertEqual(ReleaseTests.cli(self, "apply"), 1)
        self.session_factory.assert_not_called()

    def test_lost_assumption_and_secret_exception_remain_incomplete(self):
        self.source_sts.assume_role.side_effect = RuntimeError(
            "PRIVATE_PROVIDER_BODY PRIVATE_SECRET PRIVATE_TOKEN"
        )
        packet = {**self.packet, "account": ACCOUNT}
        (self.directory / "packet.json").write_text(json.dumps(packet))
        (self.directory / "plan.json").write_text("{}")
        with patch.object(release, "validate", return_value=(packet, {})):
            self.assertEqual(ReleaseTests.cli(self, "apply"), 1)
        retained = self.report.read_text()
        self.assertFalse(json.loads(retained)["completed"])
        for secret in ("PRIVATE_SECRET", "PRIVATE_TOKEN", "PRIVATE_PROVIDER_BODY"):
            self.assertNotIn(secret, retained)
        self.assertIsNone(release._SESSION)


if __name__ == "__main__":
    unittest.main()
