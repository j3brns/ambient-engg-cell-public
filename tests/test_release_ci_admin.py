"""A newly captured admin snapshot cannot bless drift in routine CI authority."""

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from infrastructure.release_commissioning import role_arn, trust
from infrastructure.release_permissions import AWS_POLICIES, build_permissions
from scripts import release_settings

ROOT = Path(__file__).resolve().parents[1]


def source_settings(account):
    source = json.loads((ROOT / "config/operational-commissioning.json").read_text())
    original = source["permissions"]["account"]
    source = json.loads(json.dumps(source).replace(original, account))
    source["permissions"]["role_arns"] = [
        f"arn:aws:iam::{account}:role/cdk-hnb659fds-cfn-exec-role-{account}-us-east-1"
    ]
    source["permissions"]["policy_arns"] = [
        source["permissions"]["application_boundary_arn"],
        *sorted(AWS_POLICIES),
    ]
    return source


def add_ci_fixture(resources, physical, authorization, account):
    source = source_settings(account)
    for action, document in build_permissions(source["permissions"]).items():
        role_id, policy_id = action.title() + "Role0123", action.title() + "Boundary4567"
        role = role_arn(account, action)
        policy = f"arn:aws:iam::{account}:policy/ambient-release/ambient-release-{action}-boundary"
        resources[role_id] = {
            "Type": "AWS::IAM::Role",
            "Properties": {
                "RoleName": role.rsplit("/", 1)[-1],
                "MaxSessionDuration": 3600,
                "Path": "/ambient-release/",
                "AssumeRolePolicyDocument": trust(source, action),
                "ManagedPolicyArns": [{"Ref": policy_id}],
                "PermissionsBoundary": {"Ref": policy_id},
            },
        }
        resources[policy_id] = {
            "Type": "AWS::IAM::ManagedPolicy",
            "Properties": {
                "Description": "",
                "ManagedPolicyName": policy.rsplit("/", 1)[-1],
                "Path": "/ambient-release/",
                "PolicyDocument": document,
            },
        }
        physical[role_id], physical[policy_id] = role.rsplit("/", 1)[-1], policy
        authorization["roles"][role] = {
            "role_id": "AROACI" + action.upper(),
            "path": "/ambient-release/",
            "trust": trust(source, action),
            "boundary": policy,
            "attached": [policy],
            "inline": {},
        }
        authorization["policies"][policy] = {"version": "v1", "document": document}


class AdminCISourceProofTests(unittest.TestCase):
    def setUp(self):
        from tests.test_release_admin import admin_fixture
        from tests.test_release_packet import config

        self.config = config()
        self.runtime = {
            "code_bucket": "bootstrap-bucket",
            "signal_bucket": "signal-bucket",
            "code_encryption": {
                "algorithm": "AES256",
                "key_arn": None,
                "key_manager": None,
                "bucket_key_enabled": False,
            },
        }
        self.template, self.rows, self.auth = admin_fixture(self.config, self.runtime)
        self.source = source_settings(self.config["account"])

    def verify(self, template, auth):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            (directory / "inputs").mkdir()
            (directory / "inputs/admin.json").write_text(json.dumps(template))
            (directory / "inputs/auth.json").write_text(json.dumps(auth))
            snapshot = {
                "template": "inputs/admin.json",
                "authorization": "inputs/auth.json",
                "resources": self.rows,
                "role_ids": {arn: role["role_id"] for arn, role in auth["roles"].items()},
            }
            packet = {
                "config": self.config,
                "runtime": self.runtime,
                "snapshots": {release_settings.ADMIN_STACK: snapshot},
            }
            with patch.object(release_settings, "commissioning_settings", return_value=self.source):
                release_settings.check_admin_snapshot(directory, packet)

    def test_all_four_source_profiles_pass(self):
        self.verify(self.template, self.auth)

    def test_adding_iam_allow_or_removing_deny_in_snapshot_and_template_fails(self):
        for action in ("prepare", "plan", "apply", "verify"):
            for broaden in (True, False):
                with self.subTest(action=action, broaden=broaden):
                    template, auth = copy.deepcopy(self.template), copy.deepcopy(self.auth)
                    policy = f"arn:aws:iam::{self.config['account']}:policy/ambient-release/ambient-release-{action}-boundary"
                    document = auth["policies"][policy]["document"]
                    if broaden:
                        document["Statement"].append(
                            {"Effect": "Allow", "Action": "iam:*", "Resource": "*"}
                        )
                    else:
                        document["Statement"] = [
                            statement
                            for statement in document["Statement"]
                            if statement["Effect"] != "Deny"
                        ]
                    template["Resources"][action.title() + "Boundary4567"]["Properties"][
                        "PolicyDocument"
                    ] = document
                    with self.assertRaisesRegex(ValueError, "CI authorization"):
                        self.verify(template, auth)

    def test_foreign_trust_and_disconnected_boundary_fail_even_in_fresh_snapshot(self):
        for action in ("prepare", "plan", "apply", "verify"):
            with self.subTest(action=action):
                template, auth = copy.deepcopy(self.template), copy.deepcopy(self.auth)
                arn = role_arn(self.config["account"], action)
                foreign = {
                    "Version": "2012-10-17",
                    "Statement": [
                        {
                            "Effect": "Allow",
                            "Action": "sts:AssumeRole",
                            "Principal": {"AWS": "arn:aws:iam::222222222222:role/foreign"},
                        }
                    ],
                }
                auth["roles"][arn]["trust"] = foreign
                template["Resources"][action.title() + "Role0123"]["Properties"][
                    "AssumeRolePolicyDocument"
                ] = foreign
                with self.assertRaisesRegex(ValueError, "CI authorization"):
                    self.verify(template, auth)
                auth = copy.deepcopy(self.auth)
                auth["roles"][arn]["attached"] = []
                with self.assertRaisesRegex(ValueError, "CI authorization"):
                    self.verify(self.template, auth)

    def test_previous_oidc_trust_cannot_be_added_to_local_sso_roles(self):
        for action in ("prepare", "plan", "apply", "verify"):
            with self.subTest(action=action):
                template, auth = copy.deepcopy(self.template), copy.deepcopy(self.auth)
                arn = role_arn(self.config["account"], action)
                previous = {
                    "Effect": "Allow",
                    "Action": "sts:AssumeRoleWithWebIdentity",
                    "Principal": {
                        "Federated": f"arn:aws:iam::{self.config['account']}:oidc-provider/token.actions.githubusercontent.com"
                    },
                }
                auth["roles"][arn]["trust"]["Statement"].append(previous)
                template["Resources"][action.title() + "Role0123"]["Properties"][
                    "AssumeRolePolicyDocument"
                ] = auth["roles"][arn]["trust"]
                with self.assertRaisesRegex(ValueError, "CI authorization"):
                    self.verify(template, auth)

    def test_template_only_permission_drift_is_rejected(self):
        template = copy.deepcopy(self.template)
        template["Resources"]["ApplyBoundary4567"]["Properties"]["PolicyDocument"]["Statement"] = []
        with self.assertRaisesRegex(ValueError, "CI template"):
            self.verify(template, self.auth)

    def test_role_properties_must_match_source_even_with_unchanged_policy(self):
        template = copy.deepcopy(self.template)
        template["Resources"]["PlanRole0123"]["Properties"]["MaxSessionDuration"] = 7200
        with self.assertRaisesRegex(ValueError, "CI template"):
            self.verify(template, self.auth)

    def test_managed_policy_properties_must_match_synthesized_source(self):
        for change in ("changed", "missing", "extra"):
            with self.subTest(change=change):
                template = copy.deepcopy(self.template)
                properties = template["Resources"]["PlanBoundary4567"]["Properties"]
                if change == "changed":
                    properties["Description"] = "unreviewed"
                elif change == "missing":
                    del properties["Description"]
                else:
                    properties["Tags"] = [{"Key": "unreviewed", "Value": "true"}]
                with self.assertRaisesRegex(ValueError, "CI template"):
                    self.verify(template, self.auth)

    def test_source_loader_reads_committed_config(self):
        self.assertEqual(
            release_settings.commissioning_settings(),
            json.loads((ROOT / "config/operational-commissioning.json").read_text()),
        )


if __name__ == "__main__":
    unittest.main()
