"""Commissioning packets bind exact role trust and reviewed GitHub requests."""

import copy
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
        "repository_owner_id": 145933556,
        "reviewer_id": 145933556,
    }


def operational():
    value = (ROOT / "config/operational-release.example.json").read_text()
    return json.loads(value.replace("111111111111", "619827396949"))


class CommissioningTests(unittest.TestCase):
    def test_trust_is_exact_provider_audience_and_two_action_environments(self):
        for action in setup.ACTIONS:
            document = setup.trust(settings(), action)
            statement = document["Statement"][0]
            self.assertEqual(statement["Action"], "sts:AssumeRoleWithWebIdentity")
            self.assertEqual(
                statement["Principal"],
                {
                    "Federated": "arn:aws:iam::619827396949:oidc-provider/token.actions.githubusercontent.com"
                },
            )
            condition = statement["Condition"]["StringEquals"]
            self.assertEqual(
                condition["token.actions.githubusercontent.com:aud"], "sts.amazonaws.com"
            )
            self.assertEqual(
                condition["token.actions.githubusercontent.com:sub"],
                [
                    f"repo:j3brns@145933556/ambient-engg-cell-public@1432605582:environment:ambient-operational-{stage}-{action}"
                    for stage in ("runtime", "application")
                ],
            )
            self.assertNotIn("*", json.dumps(document))

    def test_environment_requests_never_approve_an_artifact(self):
        result = setup.environment_plan(settings(), operational())
        self.assertTrue(result["github_only"])
        self.assertEqual(len(result["requests"]), 8)
        for request in result["requests"]:
            body = request["environment_request"]["body"]
            self.assertEqual(request["branch_request"]["body"], {"name": "main", "type": "branch"})
            self.assertEqual(
                body["deployment_branch_policy"],
                {"protected_branches": False, "custom_branch_policies": True},
            )
            if request["environment"].endswith(("-plan", "-apply")):
                self.assertEqual(body["reviewers"], [{"type": "User", "id": 145933556}])
            self.assertFalse(any("APPROVED" in name for name in request["variables"]))
            self.assertEqual(len(request["approval_variables_initially_unset"]), 2)

    def test_wrong_target_and_wildcard_repository_rejected(self):
        bad = settings()
        bad["repository"] = "j3brns/*"
        with self.assertRaises(ValueError):
            setup.environment_plan(bad, operational())
        bad = operational()
        bad["account"] = "222222222222"
        with self.assertRaises(ValueError):
            setup.environment_plan(settings(), bad)
        bad = copy.deepcopy(settings())
        bad["reviewer_id"] = True
        with self.assertRaises(ValueError):
            setup.validate_settings(bad)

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
            ):
                approved = packet.prepare(directory, REVISION, settings(), operational())
                before = (directory / "commissioning.json").read_bytes()
                self.assertFalse(packet.verify(directory, REVISION, approved)["approved"])
                with self.assertRaises(ValueError):
                    packet.verify(directory, REVISION, "")
                (directory / "inputs/assembly/roles.json").write_text("modified")
                with self.assertRaises(ValueError):
                    packet.verify(directory, REVISION, approved)
                self.assertEqual((directory / "commissioning.json").read_bytes(), before)
                self.assertEqual(directory.stat().st_mode & 0o777, 0o700)

    def test_unknown_action_cannot_expand_trust(self):
        with self.assertRaises(ValueError):
            setup.trust(settings(), "destroy")


if __name__ == "__main__":
    unittest.main()
