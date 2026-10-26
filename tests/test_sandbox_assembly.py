"""A matching seal cannot approve unsafe rehearsal execution controls."""

import copy
import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import sandbox_assembly as assembly
from scripts import sandbox_delivery as delivery

ACCOUNT = "111111111111"
REVISION = "a" * 40
BOUNDARY = f"arn:aws:iam::{ACCOUNT}:policy/rehearsal-boundary"
ROLES = {
    "assumeRoleArn": f"arn:aws:iam::{ACCOUNT}:role/deploy",
    "cloudFormationExecutionRoleArn": f"arn:aws:iam::{ACCOUNT}:role/execute",
}


def write_assembly(directory):
    role = {
        "Type": "AWS::IAM::Role",
        "Properties": {
            "PermissionsBoundary": BOUNDARY,
            "Path": assembly.role_path(BOUNDARY),
            "Policies": [
                {
                    "PolicyName": "rehearsal",
                    "PolicyDocument": {
                        "Statement": [
                            {
                                "Effect": "Deny",
                                "Resource": "*",
                                "Action": ["bedrock:*", "bedrock-agentcore:*"],
                            }
                        ]
                    },
                }
            ],
        },
    }
    artifacts = {}
    for stack in assembly.STACKS:
        filename = f"{stack}.template.json"
        artifacts[stack] = {
            "type": "aws:cloudformation:stack",
            "environment": f"aws://{ACCOUNT}/{assembly.REGION}",
            "properties": {"templateFile": filename, **ROLES},
        }
        resources = {"Role": copy.deepcopy(role)}
        if stack == assembly.STACKS[1]:
            resources.update(
                {
                    "Worker": {
                        "Type": "AWS::Lambda::Function",
                        "Properties": {
                            "FunctionName": "amb-sandbox-job-execution",
                            "Handler": "ambient_cell.platform.job_execution.handler",
                            "ReservedConcurrentExecutions": 0,
                        },
                    },
                    "Scheduler": {
                        "Type": "AWS::Lambda::Function",
                        "Properties": {
                            "FunctionName": "amb-sandbox-scheduler",
                            "Handler": "ambient_cell.platform.scheduler.handler",
                        },
                    },
                    "Queue": {"Type": "AWS::SQS::Queue"},
                    "Mapping": {
                        "Type": "AWS::Lambda::EventSourceMapping",
                        "Properties": {
                            "FunctionName": {"Ref": "Worker"},
                            "Enabled": False,
                            "EventSourceArn": {"Fn::GetAtt": ["Queue", "Arn"]},
                        },
                    },
                    "Rule": {
                        "Type": "AWS::Events::Rule",
                        "Properties": {
                            "ScheduleExpression": "rate(1 minute)",
                            "State": "DISABLED",
                            "Targets": [{"Arn": {"Fn::GetAtt": ["Scheduler", "Arn"]}}],
                        },
                    },
                }
            )
        (directory / filename).write_text(json.dumps({"Resources": resources}))
    (directory / "manifest.json").write_text(json.dumps({"artifacts": artifacts}))


def unchecked_seal(directory):
    # Represents an otherwise correctly sealed artifact from an older preparation.
    review = {
        "source_revision": REVISION,
        "account": ACCOUNT,
        "region": assembly.REGION,
        "cdk_version": assembly.CDK_VERSION,
        "files": assembly.inventory(directory),
    }
    encoded = json.dumps(review, sort_keys=True, separators=(",", ":")).encode()
    (directory / "review.json").write_bytes(encoded)
    return hashlib.sha256(encoded).hexdigest()


class AssemblyTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.directory = self.root / "assembly"
        self.directory.mkdir()
        write_assembly(self.directory)
        self.template = self.directory / "amb-sandbox-MultiAgent.template.json"

    def mutate(self, change):
        data = json.loads(self.template.read_text())
        change(data["Resources"])
        self.template.write_text(json.dumps(data))

    def seal(self):
        return assembly.seal(self.directory, REVISION, ACCOUNT, BOUNDARY)

    def verify(self, digest, revision=REVISION, boundary=BOUNDARY, roles=None):
        assembly.verify(self.directory, revision, digest, ACCOUNT, boundary, roles or ROLES)

    def reject_even_with_matching_seal(self):
        with self.assertRaises(ValueError):
            self.seal()
        digest = unchecked_seal(self.directory)
        with self.assertRaises(ValueError):
            self.verify(digest)

    def test_valid_disabled_rehearsal_passes_and_extra_file_invalidates_seal(self):
        digest = self.seal()
        self.verify(digest)
        (self.directory / "asset.txt").write_text("unexpected")
        with self.assertRaises(ValueError):
            self.verify(digest)

    def test_wrong_revision_or_digest_rejected(self):
        digest = self.seal()
        for revision, approved in (("b" * 40, digest), (REVISION, "0" * 64), (REVISION, "")):
            with self.subTest(revision=revision, approved=approved), self.assertRaises(ValueError):
                self.verify(approved, revision)

    def test_missing_runtime_deny_rejected(self):
        self.mutate(lambda r: r["Role"]["Properties"].update(Policies=[]))
        self.reject_even_with_matching_seal()

    def test_missing_or_different_boundary_rejected(self):
        digest = self.seal()
        for value in ("", f"arn:aws:iam::{ACCOUNT}:policy/other"):
            with self.subTest(boundary=value), self.assertRaises(ValueError):
                self.verify(digest, boundary=value)

    def test_role_outside_dedicated_namespace_rejected(self):
        self.mutate(lambda r: r["Role"]["Properties"].update(Path="/"))
        self.reject_even_with_matching_seal()

    def test_delegated_roles_must_match_reviewed_assembly(self):
        with self.assertRaises(ValueError):
            self.verify(
                self.seal(), roles={**ROLES, "assumeRoleArn": f"arn:aws:iam::{ACCOUNT}:role/other"}
            )

    def test_external_asset_source_rejected(self):
        path = self.directory / "manifest.json"
        manifest = json.loads(path.read_text())
        manifest["artifacts"]["assets"] = {
            "type": "cdk:asset-manifest",
            "properties": {"file": "assets.json"},
        }
        path.write_text(json.dumps(manifest))
        (self.directory / "assets.json").write_text(
            json.dumps(
                {
                    "files": {
                        "x": {
                            "source": {"path": "/tmp/unsealed", "packaging": "file"},
                            "destinations": {},
                        }
                    }
                }
            )
        )
        self.reject_even_with_matching_seal()

    def test_symlink_asset_rejected(self):
        (self.directory / "link").symlink_to("/tmp")
        with self.assertRaises(ValueError):
            self.seal()

    def test_positive_missing_or_malformed_worker_reservation_rejected(self):
        for value in (20, 1, -1, None, False, True, "0", {"Ref": "Capacity"}, "missing"):
            with self.subTest(value=value):
                write_assembly(self.directory)

                def change(resources, value=value):
                    props = resources["Worker"]["Properties"]
                    if value == "missing":
                        props.pop("ReservedConcurrentExecutions")
                    else:
                        props["ReservedConcurrentExecutions"] = value

                self.mutate(change)
                self.reject_even_with_matching_seal()

    def test_other_function_reservations_and_provisioning_rejected(self):
        for kind, properties in (
            ("AWS::Lambda::Function", {"ReservedConcurrentExecutions": 1}),
            ("AWS::Lambda::Function", {"ReservedConcurrentExecutions": False}),
            (
                "AWS::Lambda::Version",
                {"ProvisionedConcurrencyConfig": {"ProvisionedConcurrentExecutions": 1}},
            ),
            (
                "AWS::Lambda::Alias",
                {"ProvisionedConcurrencyConfig": {"ProvisionedConcurrentExecutions": 0}},
            ),
            (
                "AWS::ApplicationAutoScaling::ScalableTarget",
                {"ScalableDimension": "lambda:function:ProvisionedConcurrency"},
            ),
        ):
            with self.subTest(kind=kind, properties=properties):
                write_assembly(self.directory)
                self.mutate(
                    lambda r, kind=kind, properties=properties: r.update(
                        Extra={"Type": kind, "Properties": properties}
                    )
                )
                self.reject_even_with_matching_seal()

    def test_missing_enabled_or_misdirected_triggers_rejected(self):
        changes = [
            lambda r: r.pop("Worker"),
            lambda r: r["Worker"]["Properties"].update(Handler="other.handler"),
            lambda r: r.pop("Mapping"),
            lambda r: r.pop("Queue"),
            lambda r: r["Mapping"]["Properties"].pop("EventSourceArn"),
            lambda r: r["Mapping"]["Properties"].pop("Enabled"),
            lambda r: r["Mapping"]["Properties"].update(Enabled=True),
            lambda r: r["Mapping"]["Properties"].update(Enabled=0),
            lambda r: r["Mapping"]["Properties"].update(FunctionName={"Ref": "Scheduler"}),
            lambda r: r.pop("Rule"),
            lambda r: r["Rule"]["Properties"].pop("State"),
            lambda r: r["Rule"]["Properties"].update(State="ENABLED"),
            lambda r: r["Rule"]["Properties"].update(
                Targets=[{"Arn": {"Fn::GetAtt": ["Worker", "Arn"]}}]
            ),
        ]
        for change in changes:
            with self.subTest(change=changes.index(change)):
                write_assembly(self.directory)
                self.mutate(change)
                self.reject_even_with_matching_seal()

    def test_bad_sealed_deployment_never_constructs_aws_clients(self):
        self.mutate(lambda r: r["Worker"]["Properties"].update(ReservedConcurrentExecutions=20))
        digest = unchecked_seal(self.directory)
        with self.assertRaisesRegex(ValueError, "concurrency"):
            self.verify(digest)
        with (
            patch.object(delivery, "ROOT", self.root),
            patch.object(delivery, "ASSEMBLY", self.directory),
            patch.object(delivery, "ACCOUNT", ACCOUNT),
            patch.object(delivery, "client") as client,
            patch.object(delivery, "run") as command,
            patch.object(sys, "argv", ["delivery", "deploy", "--revision", REVISION]),
            patch("builtins.print"),
            patch.dict(
                os.environ,
                {
                    "APPLICATION_PERMISSIONS_BOUNDARY_ARN": BOUNDARY,
                    "CDK_DEPLOY_ROLE_ARN": ROLES["assumeRoleArn"],
                    "CDK_EXECUTION_ROLE_ARN": ROLES["cloudFormationExecutionRoleArn"],
                    "SANDBOX_APPROVED_ASSEMBLY_SHA256": digest,
                },
            ),
        ):
            self.assertEqual(delivery.main(), 1)
        client.assert_not_called()
        command.assert_not_called()
        report = json.loads((self.root / "dist/verification/sandbox-operation.json").read_text())
        self.assertFalse(report["completed"])
        self.assertEqual(report["phase"], "preflight")
        self.assertEqual(report["error_type"], "ValueError")
