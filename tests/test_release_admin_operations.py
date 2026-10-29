"""Administrator plans stay review-bound and never replay uncertain effects."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from scripts import release_admin_operations as admin
from scripts import release_changes as cf
from scripts.release_admin_verify import commissioning_authorization, commissioning_delta
from scripts.release_settings import authority_binding

ACCOUNT = "619827396949"
REVISION = "a" * 40


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def boundary_review(directory: Path):
    inputs = directory / "inputs"
    inputs.mkdir(parents=True)
    old = {
        "Resources": {
            "SandboxApplicationBoundary": {
                "Type": "AWS::IAM::ManagedPolicy",
                "Properties": {"PolicyDocument": {"Statement": []}},
            }
        }
    }
    desired = json.loads(json.dumps(old))
    desired["Resources"]["SandboxApplicationBoundary"]["Properties"]["PolicyDocument"] = {
        "Statement": [{"Effect": "Deny", "Action": "iam:*", "Resource": "*"}]
    }
    files = {}
    boundary_arn = f"arn:aws:iam::{ACCOUNT}:policy/ambient-sandbox-application-boundary"
    toolkit_resources = [
        {
            "logical_id": "SandboxApplicationBoundary",
            "physical_id": boundary_arn,
            "type": "AWS::IAM::ManagedPolicy",
        }
    ]
    authorization = {
        "schema": 1,
        "account": ACCOUNT,
        "roles": {},
        "policies": {
            boundary_arn: {
                "version": "v1",
                "document": old["Resources"]["SandboxApplicationBoundary"]["Properties"][
                    "PolicyDocument"
                ],
            }
        },
    }
    for name, value in (
        ("inputs/existing-template.json", old),
        ("inputs/desired-template.json", desired),
        (
            "inputs/release-identity.json",
            {"account": ACCOUNT, "application_boundary_arn": boundary_arn},
        ),
        ("inputs/toolkit-snapshot.json", {"resources": toolkit_resources}),
        ("inputs/toolkit-authorization.json", authorization),
    ):
        raw = encoded(value)
        (directory / name).write_bytes(raw)
        files[name] = hashlib.sha256(raw).hexdigest()
    review = {
        "schema": 2,
        "kind": "administrator_boundary_update",
        "source_revision": REVISION,
        "account": ACCOUNT,
        "region": "us-east-1",
        "authority": authority_binding(),
        "files": files,
        "stack_id": f"arn:aws:cloudformation:us-east-1:{ACCOUNT}:stack/CDKToolkit/abc",
        "role_arn": None,
        "parameters": [{"ParameterKey": "Keep", "ParameterValue": "original"}],
        "use_previous_parameters": True,
        "routine_execution_forbidden": True,
        "existing_template_sha256": cf.digest(old),
        "desired_template_sha256": cf.digest(desired),
        "approved": False,
    }
    (directory / "admin-boundary.json").write_bytes(encoded(review))
    return review, old, desired


class AdminOperationsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.review, self.old, self.desired = boundary_review(self.directory)
        self.report = Mock()
        self.cfn = Mock()
        self.clients = lambda service: self.cfn

    def test_boundary_input_rejects_any_change_outside_policy_document(self):
        admin._input("boundary", self.directory, self.review)
        changed = json.loads((self.directory / "inputs/desired-template.json").read_text())
        changed["Resources"]["Unexpected"] = {"Type": "AWS::SNS::Topic"}
        raw = encoded(changed)
        (self.directory / "inputs/desired-template.json").write_bytes(raw)
        self.review["files"]["inputs/desired-template.json"] = hashlib.sha256(raw).hexdigest()
        self.review["desired_template_sha256"] = cf.digest(changed)
        (self.directory / "admin-boundary.json").write_bytes(encoded(self.review))
        with self.assertRaises(ValueError):
            admin._input("boundary", self.directory, self.review)

    def test_update_snapshot_accepts_both_stable_stack_states(self):
        entry = {"stack_id": self.review["stack_id"], "role_arn": None, "parameters": []}
        current = {"StackId": entry["stack_id"], "RoleARN": None, "Parameters": []}
        with (
            patch.object(cf, "stack") as stack,
            patch.object(cf, "template", return_value=self.old),
        ):
            for status in ("CREATE_COMPLETE", "UPDATE_COMPLETE"):
                stack.return_value = {**current, "StackStatus": status}
                self.assertEqual(admin._snapshot(self.cfn, entry, self.old)["StackStatus"], status)
            stack.return_value = {**current, "StackStatus": "ROLLBACK_COMPLETE"}
            with self.assertRaisesRegex(ValueError, "reviewed state"):
                admin._snapshot(self.cfn, entry, self.old)

    def test_commissioning_update_allows_only_apply_boundary_document(self):
        old = {
            "Resources": {
                "Apply": {
                    "Type": "AWS::IAM::ManagedPolicy",
                    "Properties": {
                        "ManagedPolicyName": "ambient-release-apply-boundary",
                        "PolicyDocument": {"Statement": []},
                    },
                },
                "Stable": {"Type": "AWS::IAM::Role", "Properties": {"RoleName": "stable"}},
            }
        }
        desired = json.loads(json.dumps(old))
        desired["Resources"]["Apply"]["Properties"]["PolicyDocument"] = {
            "Statement": [{"Effect": "Allow", "Action": "example:Action", "Resource": "*"}]
        }
        commissioning_delta(old, desired)
        for change in ("role", "policy-name", "extra"):
            changed = json.loads(json.dumps(desired))
            if change == "role":
                changed["Resources"]["Stable"]["Properties"]["RoleName"] = "changed"
            elif change == "policy-name":
                changed["Resources"]["Apply"]["Properties"]["ManagedPolicyName"] = "changed"
            else:
                changed["Resources"]["Unexpected"] = {"Type": "AWS::SNS::Topic"}
            with self.subTest(change=change), self.assertRaises(ValueError):
                commissioning_delta(old, changed)

    def test_commissioning_change_set_is_exact_static_policy_update(self):
        desired = {
            "Resources": {
                "ApplyBoundary": {
                    "Type": "AWS::IAM::ManagedPolicy",
                    "Properties": {
                        "ManagedPolicyName": "ambient-release-apply-boundary",
                        "PolicyDocument": {"Statement": []},
                    },
                }
            }
        }
        change = {
            "Type": "Resource",
            "ResourceChange": {
                "Action": "Modify",
                "LogicalResourceId": "ApplyBoundary",
                "ResourceType": "AWS::IAM::ManagedPolicy",
                "Replacement": "False",
                "Scope": ["Properties"],
                "Details": [
                    {
                        "Evaluation": "Static",
                        "Target": {
                            "Attribute": "Properties",
                            "Name": "PolicyDocument",
                            "RequiresRecreation": "Never",
                        },
                    }
                ],
            },
        }
        admin.inspect_commissioning_update(desired, [change])
        for field, value in (
            ("Action", "Add"),
            ("LogicalResourceId", "Other"),
            ("Replacement", "True"),
        ):
            changed = json.loads(json.dumps(change))
            changed["ResourceChange"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                admin.inspect_commissioning_update(desired, [changed])

    def test_commissioning_authorization_rejects_session_duration_drift(self):
        template = {
            "Resources": {
                "ApplyRole": {
                    "Type": "AWS::IAM::Role",
                    "Properties": {
                        "RoleName": "ambient-release-apply",
                        "Path": "/ambient-release/",
                        "MaxSessionDuration": 3600,
                        "AssumeRolePolicyDocument": {
                            "Version": "2012-10-17",
                            "Statement": [],
                        },
                    },
                }
            }
        }
        arn = f"arn:aws:iam::{ACCOUNT}:role/ambient-release/ambient-release-apply"
        actual = {
            "schema": 1,
            "account": ACCOUNT,
            "roles": {
                arn: {
                    "role_id": "AROATEST123",
                    "path": "/ambient-release/",
                    "trust": {"Version": "2012-10-17", "Statement": []},
                    "boundary": None,
                    "attached": [],
                    "inline": {},
                }
            },
            "policies": {},
        }
        iam = Mock()
        cfn = Mock()
        cfn.describe_stacks.return_value = {"Stacks": [{"StackId": "stack-id"}]}

        def clients(service):
            return {"iam": iam, "cloudformation": cfn}[service]

        with (
            patch(
                "scripts.release_live.physical_resources",
                return_value=[
                    {
                        "logical_id": "ApplyRole",
                        "physical_id": "ambient-release-apply",
                        "type": "AWS::IAM::Role",
                    }
                ],
            ),
            patch("scripts.release_authorization.capture_authorization", return_value=actual),
        ):
            iam.get_role.return_value = {"Role": {"MaxSessionDuration": 3600}}
            commissioning_authorization(template, ACCOUNT, clients)
            iam.get_role.return_value = {"Role": {"MaxSessionDuration": 43200}}
            with self.assertRaisesRegex(ValueError, "session duration"):
                commissioning_authorization(template, ACCOUNT, clients)

    def test_plan_prepares_only_and_persists_immutable_identity(self):
        stack_id = self.review["stack_id"]
        review_sha = hashlib.sha256(
            (self.directory / "admin-boundary.json").read_bytes()
        ).hexdigest()
        change_name = "ambient-admin-boundary-" + review_sha[:32]
        change_id = f"arn:aws:cloudformation:us-east-1:{ACCOUNT}:changeSet/{change_name}/def"
        current = {
            "StackId": stack_id,
            "StackStatus": "UPDATE_COMPLETE",
            "RoleARN": None,
            "Parameters": self.review["parameters"],
        }
        prepared = {
            "StackId": stack_id,
            "StackName": "CDKToolkit",
            "ChangeSetId": change_id,
            "ChangeSetName": change_name,
            "Status": "CREATE_COMPLETE",
            "ExecutionStatus": "AVAILABLE",
            "Capabilities": ["CAPABILITY_NAMED_IAM"],
            "Parameters": self.review["parameters"],
            "Changes": [],
        }
        self.cfn.create_change_set.return_value = {"StackId": stack_id, "Id": change_id}
        changes = [
            {
                "Type": "Resource",
                "ResourceChange": {
                    "Action": "Modify",
                    "LogicalResourceId": "SandboxApplicationBoundary",
                    "ResourceType": "AWS::IAM::ManagedPolicy",
                    "Replacement": "False",
                    "Scope": ["Properties"],
                    "Details": [
                        {
                            "Evaluation": "Static",
                            "Target": {
                                "Attribute": "Properties",
                                "Name": "PolicyDocument",
                                "RequiresRecreation": "Never",
                            },
                        }
                    ],
                },
            }
        ]
        with (
            patch.object(cf, "stack", return_value=current),
            patch.object(cf, "template", side_effect=[self.old, self.desired, self.old]),
            patch.object(cf, "describe_change", return_value=prepared),
            patch.object(cf, "wait_prepared", return_value=prepared),
            patch.object(cf, "inspect_scope"),
            patch.object(cf, "inspect_toolkit"),
            patch.object(cf, "bounded_changes", return_value=changes),
            patch.object(admin, "verify_toolkit_authorization"),
        ):
            result = admin.plan("boundary", self.directory, self.review, self.clients, self.report)
        self.cfn.execute_change_set.assert_not_called()
        self.assertEqual(json.loads((self.directory / "admin-plan.json").read_text()), result)
        self.assertEqual(result["authority"], authority_binding())
        self.assertEqual(result["stack_id"], stack_id)
        self.assertEqual(result["change_set_id"], change_id)

    def test_lost_execute_ack_is_never_replayed(self):
        plan = {
            "schema": 1,
            "kind": "boundary",
            "review_sha256": hashlib.sha256(
                (self.directory / "admin-boundary.json").read_bytes()
            ).hexdigest(),
            "source_revision": REVISION,
            "account": ACCOUNT,
            "region": "us-east-1",
            "authority": authority_binding(),
            "stack_name": "CDKToolkit",
            "stack_id": self.review["stack_id"],
            "change_set_name": "ambient-admin-boundary-abc",
            "change_set_id": (
                f"arn:aws:cloudformation:us-east-1:{ACCOUNT}:changeSet/"
                "ambient-admin-boundary-abc/def"
            ),
            "change_type": "UPDATE",
            "create_client_token": "ambient-admin-boundary-abc",
            "template": "inputs/desired-template.json",
            "template_sha256": self.review["files"]["inputs/desired-template.json"],
            "previous_template": "inputs/existing-template.json",
            "parameters": self.review["parameters"],
            "role_arn": None,
            "capabilities": ["CAPABILITY_NAMED_IAM"],
            "changes": [],
        }
        (self.directory / "admin-plan.json").write_bytes(encoded(plan))
        current = {
            "StackId": plan["stack_id"],
            "StackStatus": "UPDATE_COMPLETE",
            "RoleARN": None,
            "Parameters": plan["parameters"],
        }
        with (
            patch.object(admin, "check_plan", return_value=(self.desired, self.old)),
            patch.object(admin, "_inspect", return_value={"execution_status": "AVAILABLE"}),
            patch.object(admin, "_snapshot", return_value=current),
            patch.object(admin, "verify_toolkit_authorization"),
        ):
            self.cfn.execute_change_set.side_effect = TimeoutError("PRIVATE_PROVIDER_BODY")
            with self.assertRaises(TimeoutError):
                admin.apply(
                    "boundary", self.directory, self.review, plan, self.clients, self.report
                )
            with self.assertRaisesRegex(RuntimeError, "unknown"):
                admin.apply(
                    "boundary", self.directory, self.review, plan, self.clients, self.report
                )
        self.cfn.execute_change_set.assert_called_once()
        self.assertNotIn(
            "PRIVATE_PROVIDER_BODY", (self.directory / "admin-state/transaction.json").read_text()
        )

    def test_preapply_toolkit_iam_drift_blocks_execution(self):
        plan = {
            "review_sha256": "a" * 64,
            "packet_sha256": "a" * 64,
            "stack_name": "CDKToolkit",
            "stack_id": self.review["stack_id"],
            "change_set_name": "ambient-admin-boundary-abc",
            "change_set_id": (
                f"arn:aws:cloudformation:us-east-1:{ACCOUNT}:changeSet/"
                "ambient-admin-boundary-abc/def"
            ),
        }
        current = {
            "StackId": plan["stack_id"],
            "StackStatus": "UPDATE_COMPLETE",
            "RoleARN": None,
            "Parameters": self.review["parameters"],
        }
        with (
            patch.object(admin, "check_plan", return_value=(self.desired, self.old)),
            patch.object(admin, "_load", return_value=(plan, b"{}")),
            patch.object(admin, "_inspect", return_value={"execution_status": "AVAILABLE"}),
            patch.object(admin, "_snapshot", return_value=current),
            patch.object(
                admin,
                "verify_toolkit_authorization",
                side_effect=ValueError("live IAM drift"),
            ),
        ):
            with self.assertRaisesRegex(ValueError, "live IAM drift"):
                admin.apply(
                    "boundary", self.directory, self.review, plan, self.clients, self.report
                )
        self.cfn.execute_change_set.assert_not_called()

    def test_cross_authority_plan_is_rejected(self):
        plan = {
            "schema": 1,
            "kind": "boundary",
            "review_sha256": hashlib.sha256(
                (self.directory / "admin-boundary.json").read_bytes()
            ).hexdigest(),
            "source_revision": REVISION,
            "account": ACCOUNT,
            "region": "us-east-1",
            "authority": {**authority_binding(), "source_role_id": "AROACHANGED"},
            "stack_name": "CDKToolkit",
            "stack_id": self.review["stack_id"],
            "change_set_name": "ambient-admin-boundary-abc",
            "change_set_id": (
                f"arn:aws:cloudformation:us-east-1:{ACCOUNT}:changeSet/"
                "ambient-admin-boundary-abc/def"
            ),
            "change_type": "UPDATE",
            "create_client_token": "ambient-admin-boundary-abc",
            "template": "inputs/desired-template.json",
            "template_sha256": self.review["files"]["inputs/desired-template.json"],
            "previous_template": "inputs/existing-template.json",
            "parameters": self.review["parameters"],
            "role_arn": None,
            "capabilities": ["CAPABILITY_NAMED_IAM"],
            "changes": [],
        }
        with self.assertRaises(ValueError):
            admin.check_plan("boundary", self.directory, self.review, plan)

    def test_completed_boundary_verification_requires_live_default_document(self):
        from scripts import release_authorization, release_live

        snapshot = json.loads((self.directory / "inputs/toolkit-snapshot.json").read_text())
        actual = json.loads((self.directory / "inputs/toolkit-authorization.json").read_text())
        compared = []
        with (
            patch.object(release_live, "physical_resources", return_value=snapshot["resources"]),
            patch.object(release_authorization, "capture_authorization", return_value=actual),
            patch.object(
                release_authorization,
                "compare_authorization",
                side_effect=lambda current, expected: compared.append(expected),
            ),
        ):
            admin.verify_toolkit_authorization(
                self.directory, self.review, self.desired, self.clients, completed=True
            )
        boundary = next(iter(compared[0]["policies"]))
        self.assertIsNone(compared[0]["policies"][boundary]["version"])
        self.assertEqual(
            compared[0]["policies"][boundary]["document"],
            self.desired["Resources"]["SandboxApplicationBoundary"]["Properties"]["PolicyDocument"],
        )


if __name__ == "__main__":
    unittest.main()
