"""Commissioning packets bind exact local SSO role trust and immutable identities."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from infrastructure import release_commissioning as setup
from scripts import release_commissioning as packet
from tests.test_release_permissions import configuration

ROOT = Path(__file__).resolve().parents[1]
REVISION = "a" * 40


def settings():
    return {
        "permissions": configuration(),
        "runtime": {
            "model_id": "amazon.nova-lite-v1:0",
            "guardrail_id": "guardrail123",
            "guardrail_version": "1",
            "signal_bucket": "reviewed-signals",
            "code_bucket_key_enabled": False,
        },
        "repository": "j3brns/ambient-engg-cell-public",
        "repository_id": 1432605582,
        "authority_mode": "local-sso",
        "source_role_arn": "arn:aws:iam::619827396949:role/aws-reserved/sso.amazonaws.com/AWSReservedSSO_ambient-admin_61a01c54155fc6eb",
        "source_role_id": "AROAZAUEXQFK2VBJMKRXT",
    }


def operational():
    value = (ROOT / "config/operational-release.example.json").read_text()
    return json.loads(value.replace("111111111111", "619827396949"))


class CommissioningTests(unittest.TestCase):
    def test_trust_is_exact_local_sso_role_only(self):
        for action in setup.ACTIONS:
            self.assertEqual(
                setup.trust(settings(), action),
                {
                    "Version": "2012-10-17",
                    "Statement": [
                        {
                            "Effect": "Allow",
                            "Action": "sts:AssumeRole",
                            "Principal": {"AWS": settings()["source_role_arn"]},
                        }
                    ],
                },
            )

    def test_local_authority_proposes_no_environment_requests(self):
        result = setup.authority_plan(settings(), operational())
        self.assertEqual(result["requests"], [])
        self.assertFalse(result["github_enabled"])
        self.assertFalse(result["gitlab_enabled"])
        self.assertEqual(set(result["action_roles"]), set(setup.ACTIONS))
        self.assertEqual(result["source_role_id"], settings()["source_role_id"])
        self.assertTrue(result["requires_explicit_packet_and_plan_approvals"])

    def test_source_role_replacement_fails_preflight(self):
        role = {"Arn": settings()["source_role_arn"], "RoleId": settings()["source_role_id"]}
        setup.validate_source_role(settings(), role)
        for key in ("Arn", "RoleId"):
            with self.assertRaises(ValueError):
                setup.validate_source_role(settings(), {**role, key: "different"})

    def test_wrong_target_or_ambiguous_source_authority_rejected(self):
        for key, value in (
            ("repository", "j3brns/*"),
            ("authority_mode", "github-oidc"),
            ("source_role_arn", "arn:aws:iam::619827396949:root"),
            (
                "source_role_arn",
                settings()["source_role_arn"].replace("619827396949", "222222222222"),
            ),
            ("source_role_id", "*"),
        ):
            with self.assertRaises(ValueError):
                setup.validate_settings({**settings(), key: value})
        bad = operational()
        bad["account"] = "222222222222"
        with self.assertRaises(ValueError):
            setup.authority_plan(settings(), bad)

    def test_packet_tampering_and_empty_approval_rejected_offline(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary) / "review"

            def synthesize(config, output):
                output.mkdir()
                (output / "roles.json").write_text('{"Resources":{}}')
                return {"Resources": {}}

            with (
                patch.object(packet, "require_source"),
                patch.object(packet, "synthesize", side_effect=synthesize),
                patch.object(packet, "validate_admin_template"),
            ):
                approved = packet.prepare(directory, REVISION, settings(), operational())
                before = (directory / "commissioning.json").read_bytes()
                review = packet.verify(directory, REVISION, approved)
                self.assertFalse(review["approved"])
                self.assertEqual(review["schema"], 3)
                self.assertEqual(review["scope"]["github_environments"], 0)
                self.assertFalse((directory / "inputs/github-environments.json").exists())
                self.assertTrue((directory / "inputs/local-authority.json").is_file())
                with self.assertRaises(ValueError):
                    packet.verify(directory, REVISION, "")
                (directory / "inputs/assembly/roles.json").write_text("modified")
                with self.assertRaises(ValueError):
                    packet.verify(directory, REVISION, approved)
                self.assertEqual((directory / "commissioning.json").read_bytes(), before)
                self.assertEqual(directory.stat().st_mode & 0o777, 0o700)

    def test_old_mutable_ceiling_commissioning_schema_is_rejected(self):
        import hashlib

        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary) / "old"

            def synthesize(config, output):
                output.mkdir()
                (output / "roles.json").write_text('{"Resources":{}}')
                return {"Resources": {}}

            with (
                patch.object(packet, "require_source"),
                patch.object(packet, "synthesize", side_effect=synthesize),
            ):
                packet.prepare(directory, REVISION, settings(), operational())
                manifest = directory / "commissioning.json"
                value = json.loads(manifest.read_text())
                value["schema"] = 2
                raw = packet.canonical(value)
                manifest.write_bytes(raw)
                with self.assertRaises(ValueError):
                    packet.verify(directory, REVISION, hashlib.sha256(raw).hexdigest())

    def test_boundary_export_is_admin_only_and_does_not_grant_execution(self):
        from scripts import release_packet, release_settings

        with tempfile.TemporaryDirectory() as temporary:
            release = Path(temporary) / "application"
            inputs = release / "inputs"
            inputs.mkdir(parents=True)
            old = {
                "Resources": {
                    "SandboxApplicationBoundary": {
                        "Properties": {"PolicyDocument": {"Statement": []}}
                    }
                }
            }
            desired = json.loads(json.dumps(old))
            desired["Resources"]["SandboxApplicationBoundary"]["Properties"]["PolicyDocument"][
                "Statement"
            ] = [{"Effect": "Deny", "Action": "iam:*", "Resource": "*"}]
            (inputs / "old.json").write_text(json.dumps(old))
            (inputs / "desired.json").write_text(json.dumps(desired))
            (inputs / "authorization.json").write_text(
                json.dumps({"schema": 1, "account": "619827396949", "roles": {}, "policies": {}})
            )
            source = {
                "source_revision": REVISION,
                "authority": {
                    "authority_mode": "local-sso",
                    "source_role_arn": "fixed-source-role",
                    "source_role_id": "fixed-source-id",
                },
                "account": "619827396949",
                "region": "us-east-1",
                "config": {
                    "application_boundary_arn": "arn:aws:iam::619827396949:policy/ambient-sandbox-application-boundary"
                },
                "snapshots": {
                    "CDKToolkit": {
                        "stack_id": "fixed-stack-id",
                        "template": "inputs/old.json",
                        "authorization": "inputs/authorization.json",
                        "role_arn": None,
                        "parameters": [{"ParameterKey": "Keep", "ParameterValue": "original"}],
                        "resources": [],
                        "role_ids": {},
                    }
                },
                "templates": {"CDKToolkit": "inputs/desired.json"},
                "runtime": {
                    "arn": "fixed-runtime-arn",
                    "callers": {"chat_execution": "fixed-role-arn"},
                    "caller_role_ids": {"chat_execution": "fixed-role-id"},
                },
            }
            output = Path(temporary) / "admin-review"
            with (
                patch.object(packet, "require_source"),
                patch.object(release_packet, "verify_packet", return_value=source) as verify,
            ):
                digest = packet.prepare_boundary(output, REVISION, release, "a" * 64)
            verify.assert_called_once_with(release, REVISION, "a" * 64, "application")
            review = json.loads((output / "admin-boundary.json").read_text())
            self.assertEqual(len(digest), 64)
            self.assertEqual(review["parameters"], source["snapshots"]["CDKToolkit"]["parameters"])
            self.assertTrue(review["use_previous_parameters"])
            self.assertTrue(review["routine_execution_forbidden"])
            self.assertTrue(review["admin_required"])
            self.assertEqual(
                json.loads((output / "inputs/toolkit-snapshot.json").read_text()),
                source["snapshots"]["CDKToolkit"],
            )
            self.assertFalse(review["approved"])
            self.assertEqual(review["authority"], source["authority"])
            self.assertEqual(
                review["desired_template_sha256"],
                release_settings.admin_review(source, old, desired)["desired_template_sha256"],
            )

    def test_unknown_action_cannot_expand_trust(self):
        with self.assertRaises(ValueError):
            setup.trust(settings(), "destroy")

    def test_boundary_admin_review_requires_exact_clean_source_before_artifacts(self):
        with (
            patch.object(
                packet, "require_source", side_effect=ValueError("dirty source")
            ) as source,
            patch.object(Path, "read_bytes") as artifact,
        ):
            with self.assertRaisesRegex(ValueError, "dirty source"):
                packet._approved_review("boundary", Path("unused"), REVISION, "a" * 64)
        source.assert_called_once_with(REVISION)
        artifact.assert_not_called()

    def test_concurrent_admin_attempt_is_rejected_before_artifact_validation(self):
        with tempfile.TemporaryDirectory() as temporary:
            args = type("Args", (), {"output": Path(temporary)})()
            with (
                packet._admin_lock(args.output),
                patch.object(packet, "_run_admin_locked") as operation,
                contextlib.redirect_stdout(io.StringIO()),
            ):
                self.assertEqual(packet._run_admin(args), 1)
            operation.assert_not_called()


if __name__ == "__main__":
    unittest.main()
