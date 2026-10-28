"""Every release plan is bound to the source-selected local SSO authority."""

import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from scripts import release_cloud as cloud
from scripts import release_settings

AUTHORITY = {
    "authority_mode": "local-sso",
    "source_role_arn": (
        "arn:aws:iam::619827396949:role/aws-reserved/sso.amazonaws.com/"
        "AWSReservedSSO_ambient-admin_61a01c54155fc6eb"
    ),
    "source_role_id": "AROAZAUEXQFK2VBJMKRXT",
}


class PlanAuthorityTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        binding = patch.object(
            release_settings, "authority_binding", create=True, return_value=AUTHORITY
        )
        binding.start()
        self.addCleanup(binding.stop)
        self.packet = {
            "schema": 3,
            "authority": copy.deepcopy(AUTHORITY),
            "source_revision": "a" * 40,
            "stage": "runtime",
            "account": "619827396949",
            "region": "us-east-1",
            "snapshots": {},
        }
        raw = json.dumps(self.packet).encode()
        (self.directory / "packet.json").write_bytes(raw)
        template_value = {
            "Resources": {
                "Runtime": {
                    "Type": "AWS::BedrockAgentCore::Runtime",
                    "Properties": {
                        "AgentRuntimeArtifact": {
                            "CodeConfiguration": {
                                "Code": {
                                    "S3": {
                                        "Bucket": "bucket",
                                        "Prefix": "source.zip",
                                        "VersionId": "version",
                                    }
                                },
                                "EntryPoint": ["app.py"],
                                "Runtime": "PYTHON_3_13",
                            }
                        },
                        "AgentRuntimeName": "agent",
                        "EnvironmentVariables": {"OTEL_SDK_DISABLED": "true"},
                        "LifecycleConfiguration": {
                            "IdleRuntimeSessionTimeout": 60,
                            "MaxLifetime": 300,
                        },
                        "NetworkConfiguration": {"NetworkMode": "PUBLIC"},
                        "PlatformVersion": "V1",
                        "ProtocolConfiguration": "HTTP",
                        "RoleArn": "arn:aws:iam::619827396949:role/runtime",
                    },
                }
            }
        }
        template = json.dumps(template_value).encode()
        (self.directory / "runtime.json").write_bytes(template)
        self.entry = {
            "stack_name": "ambient-agent-runtime",
            "change_type": "CREATE",
            "template": "runtime.json",
            "template_sha256": hashlib.sha256(template).hexdigest(),
        }
        self.plan = {
            "schema": 2,
            "authority": copy.deepcopy(AUTHORITY),
            **{key: self.packet[key] for key in ("source_revision", "stage", "account", "region")},
            "packet_sha256": hashlib.sha256(raw).hexdigest(),
            "files": {"runtime.json": self.entry["template_sha256"]},
            "change_sets": [self.entry],
            "runtime": {
                "hardening": cloud.release_runtime.hardening_plan(
                    template_value, hashlib.sha256(raw).hexdigest()
                )
            },
        }

    def test_plan_binds_authority_and_keeps_distinct_copy(self):
        clients, report = Mock(), Mock()
        with (
            patch.object(cloud, "require_admin_ceiling"),
            patch.object(cloud.release_live, "verify_authorization"),
            patch.object(cloud, "check_context"),
            patch.object(cloud.release_runtime, "upload_runtime", return_value={}),
            patch.object(cloud.release_runtime, "runtime_template", return_value="runtime.json"),
            patch.object(cloud, "create_change", return_value=self.entry),
        ):
            plan = cloud.plan(self.directory, self.packet, clients, report)
        self.assertEqual(plan["schema"], 2)
        self.assertEqual(plan["authority"], AUTHORITY)
        cloud.check_plan(self.directory, self.packet, plan)
        self.packet["authority"]["source_role_id"] = "AROAOTHER"
        self.assertEqual(plan["authority"], AUTHORITY)
        retained = json.loads((self.directory / "plan.json").read_text())
        self.assertEqual(retained["authority"], AUTHORITY)
        self.assertEqual(set(retained["authority"]), set(AUTHORITY))

    def test_check_plan_rejects_old_missing_or_cross_authority_plans(self):
        cloud.check_plan(self.directory, self.packet, self.plan)
        mutations = [
            lambda p: p.update(schema=1),
            lambda p: p.pop("authority"),
            lambda p: p["authority"].update(authority_mode="github"),
            lambda p: p["authority"].update(
                source_role_arn=AUTHORITY["source_role_arn"] + "-other"
            ),
            lambda p: p["authority"].update(source_role_id="AROAREPLACED"),
            lambda p: p["authority"].update(credential="PRIVATE"),
        ]
        for mutate in mutations:
            candidate = copy.deepcopy(self.plan)
            mutate(candidate)
            with self.subTest(mutate=mutate), self.assertRaises(ValueError):
                cloud.check_plan(self.directory, self.packet, candidate)

    def test_bad_packet_is_rejected_before_planning_reads_or_effects(self):
        for update in (
            {"schema": 2},
            {"authority": None},
            {"authority": {**AUTHORITY, "authority_mode": "github"}},
            {"authority": {**AUTHORITY, "source_role_id": "AROAREPLACED"}},
        ):
            clients = Mock()
            with patch.object(cloud, "require_admin_ceiling") as read:
                with self.subTest(update=update), self.assertRaises(ValueError):
                    cloud.plan(self.directory, {**self.packet, **update}, clients, Mock())
            read.assert_not_called()
            clients.assert_not_called()
            self.assertFalse((self.directory / "transaction.json").exists())
            self.assertFalse((self.directory / "plan.json").exists())

    def test_cached_plan_apply_and_verify_reject_changed_authority_before_cloud_reads(self):
        candidate = copy.deepcopy(self.plan)
        candidate["authority"]["source_role_id"] = "AROAREPLACED"
        path = self.directory / "plan.json"
        path.write_text(json.dumps(candidate))
        before = path.read_bytes()
        for action in ("plan", "apply", "verify"):
            clients = Mock()
            with patch.object(cloud, "require_admin_ceiling") as read:
                with self.subTest(action=action), self.assertRaises(ValueError):
                    if action == "plan":
                        cloud.plan(self.directory, self.packet, clients, Mock())
                    else:
                        getattr(cloud, action)(
                            self.directory, self.packet, candidate, clients, Mock()
                        )
            read.assert_not_called()
            clients.assert_not_called()
            self.assertEqual(path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
