"""Operational seals reject unsafe controls without contacting AWS."""

import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from infrastructure.agent_access import execution_denies, runtime_resources
from infrastructure.bootstrap_policies import role_path
from scripts import review_agent_features as review
from scripts.sandbox_assembly import validate_templates

ACCOUNT = "111111111111"
BOUNDARY = f"arn:aws:iam::{ACCOUNT}:policy/rehearsal-boundary"
RUNTIME = f"arn:aws:bedrock-agentcore:us-east-1:{ACCOUNT}:runtime/ambient_agent-abcdefghij"
PREFIX = f"arn:aws:iam::{ACCOUNT}:role{role_path(BOUNDARY)}amb-sandbox-MultiAgent-ambsandbox"
CALLERS = {
    "chat_execution": PREFIX + "ChatExecutionRole3-abcdefghijkl",
    "job_execution": PREFIX + "TaskExecutionRoleF-abcdefghijkl",
}
DELEGATED = {
    "assumeRoleArn": f"arn:aws:iam::{ACCOUNT}:role/deploy",
    "cloudFormationExecutionRoleArn": f"arn:aws:iam::{ACCOUNT}:role/execute",
}
REVISION = "a" * 40
ROOT = Path(__file__).resolve().parents[1]


def role(runtime=None, helper=False):
    statements = execution_denies(runtime)
    if helper:
        statements += [{"Effect": "Deny", "Action": ["logs:CreateLogGroup"], "Resource": "*"}]
    return {
        "Type": "AWS::IAM::Role",
        "Properties": {
            "PermissionsBoundary": BOUNDARY,
            "Path": role_path(BOUNDARY),
            "Policies": [{"PolicyName": "controls", "PolicyDocument": {"Statement": statements}}],
        },
    }


def function(name, handler, role_id):
    return {
        "Type": "AWS::Lambda::Function",
        "Properties": {
            "FunctionName": name,
            "Handler": handler,
            "Role": {"Fn::GetAtt": [role_id, "Arn"]},
        },
    }


def write_assembly(directory):
    resources = {
        "ChatRole": role(RUNTIME),
        "JobRole": role(RUNTIME),
        "SchedulerRole": role(),
        "AutoRole": role(helper=True),
        "DeployRole": role(helper=True),
        "Chat": function(
            "amb-sandbox-chat-execution", "ambient_cell.platform.chat_execution.handler", "ChatRole"
        ),
        "Worker": function(
            "amb-sandbox-job-execution", "ambient_cell.platform.job_execution.handler", "JobRole"
        ),
        "Scheduler": function(
            "amb-sandbox-scheduler", "ambient_cell.platform.scheduler.handler", "SchedulerRole"
        ),
        "CustomS3AutoDeleteObjectsHandler": function("auto", "index.handler", "AutoRole"),
        "CustomCDKBucketDeploymentHandler": function("deploy", "index.handler", "DeployRole"),
        "Queue": {
            "Type": "AWS::SQS::Queue",
            "Properties": {"QueueName": "amb-sandbox-job-execution-queue"},
        },
        "OtherQueue": {"Type": "AWS::SQS::Queue", "Properties": {"QueueName": "dead-letter"}},
        "Mapping": {
            "Type": "AWS::Lambda::EventSourceMapping",
            "Properties": {
                "FunctionName": {"Fn::GetAtt": ["Worker", "Arn"]},
                "EventSourceArn": {"Fn::GetAtt": ["Queue", "Arn"]},
                "ScalingConfig": {"MaximumConcurrency": 2},
            },
        },
        "Schedule": {
            "Type": "AWS::Events::Rule",
            "Properties": {
                "State": "ENABLED",
                "ScheduleExpression": "rate(1 minute)",
                "Targets": [{"Arn": {"Fn::GetAtt": ["Scheduler", "Arn"]}}],
            },
        },
        "Stage": {"Type": "AWS::ApiGateway::Stage", "Properties": {"TracingEnabled": False}},
    }
    for role_id, kind in (("ChatRole", "chat_execution"), ("JobRole", "job_execution")):
        resources[role_id + "Policy"] = {
            "Type": "AWS::IAM::Policy",
            "Properties": {
                "Roles": [{"Ref": role_id}],
                "PolicyDocument": {
                    "Statement": [
                        {
                            "Effect": "Allow",
                            "Action": "bedrock-agentcore:InvokeAgentRuntime",
                            "Resource": runtime_resources(RUNTIME),
                            "Condition": {"ArnEquals": {"aws:PrincipalArn": CALLERS[kind]}},
                        }
                    ]
                },
            },
        }
    artifacts = {}
    for name, data in ((review.STACKS[0], {"IdentityRole": role()}), (review.STACKS[1], resources)):
        filename = name + ".template.json"
        (directory / filename).write_text(json.dumps({"Resources": data}))
        artifacts[name] = {
            "type": "aws:cloudformation:stack",
            "environment": f"aws://{ACCOUNT}/us-east-1",
            "properties": {"templateFile": filename, **DELEGATED},
        }
    (directory / "manifest.json").write_text(json.dumps({"artifacts": artifacts}))


class OperationalReviewTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        write_assembly(self.directory)
        self.template = self.directory / (review.STACKS[1] + ".template.json")
        self.original = json.loads(self.template.read_text())

    def seal(self, **changes):
        values = dict(
            directory=self.directory,
            revision=REVISION,
            account=ACCOUNT,
            boundary=BOUNDARY,
            runtime=RUNTIME,
            callers=CALLERS,
            delegated_roles=DELEGATED,
        )
        return review.seal_operational(**{**values, **changes})

    def reject(self, mutate):
        data = copy.deepcopy(self.original)
        mutate(data["Resources"])
        self.template.write_text(json.dumps(data))
        with self.assertRaises((ValueError, KeyError, TypeError)):
            self.seal()
        self.assertFalse((self.directory / "review.json").exists())

    def test_valid_seal_binds_inputs_files_and_remains_unapproved(self):
        digest = self.seal()
        encoded = (self.directory / "review.json").read_bytes()
        self.assertEqual(hashlib.sha256(encoded).hexdigest(), digest)
        document = json.loads(encoded)
        self.assertFalse(document["ready_to_apply"])
        self.assertEqual(document["operational_access"]["agent_caller_role_arns"], CALLERS)
        self.assertEqual(document["source_revision"], REVISION)
        self.assertEqual(
            document["files"][self.template.name],
            hashlib.sha256(self.template.read_bytes()).hexdigest(),
        )
        with self.assertRaises(ValueError):
            validate_templates(self.directory, ACCOUNT, BOUNDARY)
        self.assertEqual(self.seal(), digest)

    def test_wrong_explicit_targets_rejected(self):
        cases = [
            {"revision": "bad"},
            {"account": "222222222222"},
            {"runtime": None},
            {"runtime": RUNTIME + "/runtime-endpoint/DEFAULT"},
            {"callers": {**CALLERS, "job_execution": CALLERS["chat_execution"]}},
            {"delegated_roles": {**DELEGATED, "assumeRoleArn": "*"}},
            {
                "delegated_roles": {
                    **DELEGATED,
                    "assumeRoleArn": f"arn:aws:iam::{ACCOUNT}:role/other",
                }
            },
        ]
        for changes in cases:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.seal(**changes)

    def test_worker_reservations_and_provisioned_capacity_rejected(self):
        for value in (None, 0, 1, 20, False, "0", {"Ref": "Capacity"}):
            with self.subTest(value=value):
                self.reject(
                    lambda r, value=value: r["Worker"]["Properties"].update(
                        ReservedConcurrentExecutions=value
                    )
                )
        self.reject(
            lambda r: r.update(
                Alias={
                    "Type": "AWS::Lambda::Alias",
                    "Properties": {
                        "ProvisionedConcurrencyConfig": {"ProvisionedConcurrentExecutions": 1}
                    },
                }
            )
        )
        self.reject(
            lambda r: r.update(Scaling={"Type": "AWS::ApplicationAutoScaling::ScalableTarget"})
        )
        self.reject(lambda r: r.update(Nested={"Type": "AWS::CloudFormation::Stack"}))

    def test_disabled_or_misdirected_mapping_rejected(self):
        for changes in (
            {"Enabled": False},
            {"Enabled": "true"},
            {"Enabled": 1},
            {"ScalingConfig": {}},
            {"ScalingConfig": {"MaximumConcurrency": True}},
            {"ScalingConfig": {"MaximumConcurrency": 3}},
            {"FunctionName": {"Ref": "Chat"}},
            {"EventSourceArn": {"Ref": "OtherQueue"}},
        ):
            with self.subTest(changes=changes):
                self.reject(lambda r, changes=changes: r["Mapping"]["Properties"].update(changes))
        self.reject(lambda r: r.pop("Mapping"))

    def test_scheduler_and_tracing_must_remain_explicit(self):
        self.reject(lambda r: r["Schedule"]["Properties"].update(State="DISABLED"))
        self.reject(
            lambda r: r["Schedule"]["Properties"].update(Targets=[{"Arn": {"Ref": "Worker"}}])
        )
        self.reject(lambda r: r["Schedule"]["Properties"].update(Targets=[]))
        self.reject(lambda r: r.pop("Schedule"))
        self.reject(lambda r: r["Stage"]["Properties"].update(TracingEnabled=True))
        self.reject(lambda r: r["Stage"]["Properties"].pop("TracingEnabled"))

    def test_caller_role_bindings_and_deny_preservation(self):
        self.reject(
            lambda r: r["Worker"]["Properties"].update(Role={"Fn::GetAtt": ["ChatRole", "Arn"]})
        )
        self.reject(
            lambda r: r["Scheduler"]["Properties"].update(Role={"Fn::GetAtt": ["ChatRole", "Arn"]})
        )
        self.reject(lambda r: r["ChatRole"]["Properties"].update(Policies=[]))
        self.reject(lambda r: r["SchedulerRole"]["Properties"].update(Policies=[]))
        self.reject(lambda r: r["ChatRole"]["Properties"].update(Path="/"))
        self.reject(
            lambda r: r["AutoRole"]["Properties"]["Policies"][0]["PolicyDocument"][
                "Statement"
            ].pop()
        )

    def test_invocation_grants_cannot_broaden_or_move(self):
        mutations = [
            lambda s: s.update(Action="bedrock-agentcore:*"),
            lambda s: s.update(Action="*"),
            lambda s: s.update(Resource="*"),
            lambda s: s.update(Resource=[RUNTIME]),
            lambda s: s.pop("Condition"),
            lambda s: s.update(Condition={"ArnLike": {"aws:PrincipalArn": "*"}}),
            lambda s: s.update(
                Resource=runtime_resources(RUNTIME.replace("abcdefghij", "klmnopqrst"))
            ),
        ]
        for change in mutations:
            with self.subTest(change=change):
                self.reject(
                    lambda r, change=change: change(
                        r["ChatRolePolicy"]["Properties"]["PolicyDocument"]["Statement"][0]
                    )
                )
        self.reject(
            lambda r: r["ChatRolePolicy"]["Properties"].update(Roles=[{"Ref": "SchedulerRole"}])
        )
        self.reject(lambda r: r["ChatRolePolicy"]["Properties"]["Roles"].append({"Ref": "JobRole"}))

    def test_base_policy_and_duplicate_helpers_cannot_acquire_invocation_access(self):
        self.reject(
            lambda r: r.update(
                CustomCDKBucketDeploymentSecond=copy.deepcopy(r["CustomCDKBucketDeploymentHandler"])
            )
        )
        self.reject(lambda r: r["Chat"]["Properties"].update(Role=CALLERS["chat_execution"]))
        path = self.directory / (review.STACKS[0] + ".template.json")
        data = json.loads(path.read_text())
        data["Resources"]["ExtraPolicy"] = copy.deepcopy(
            self.original["Resources"]["ChatRolePolicy"]
        )
        path.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            self.seal()

    def test_seal_changes_with_content_and_rejects_symlinks(self):
        original = self.seal()
        (self.directory / "extra.txt").write_text("reviewed extra")
        self.assertNotEqual(self.seal(), original)
        (self.directory / "linked").symlink_to(self.template)
        with self.assertRaises(ValueError):
            self.seal()

    def test_approved_verification_does_not_reseal_changed_assets_or_inputs(self):
        digest = self.seal()
        sealed = (self.directory / "review.json").read_bytes()
        inputs = dict(
            directory=self.directory,
            revision=REVISION,
            account=ACCOUNT,
            boundary=BOUNDARY,
            runtime=RUNTIME,
            callers=CALLERS,
            delegated_roles=DELEGATED,
            approved=digest,
        )
        self.assertEqual(review.verify_operational(**inputs), digest)
        with self.assertRaises(ValueError):
            review.verify_operational(**{**inputs, "approved": "0" * 64})
        with self.assertRaises(ValueError):
            review.verify_operational(**{**inputs, "revision": "b" * 40})
        (self.directory / "new-unreviewed-file").write_text("unreviewed")
        with self.assertRaises(ValueError):
            review.verify_operational(**inputs)
        self.assertEqual((self.directory / "review.json").read_bytes(), sealed)

    def test_cli_empty_approval_rejects_without_resealing(self):
        self.seal()
        sealed = (self.directory / "review.json").read_bytes()
        (self.directory / "unreviewed.txt").write_text("changed")
        options = {
            "assembly": str(self.directory),
            "revision": REVISION,
            "account": ACCOUNT,
            "boundary-arn": BOUNDARY,
            "runtime-arn": RUNTIME,
            "chat-role-arn": CALLERS["chat_execution"],
            "job-role-arn": CALLERS["job_execution"],
            "deploy-role-arn": DELEGATED["assumeRoleArn"],
            "execution-role-arn": DELEGATED["cloudFormationExecutionRoleArn"],
            "approved-sha256": "",
        }
        args = [sys.executable, "-m", "scripts.review_agent_features"]
        for key, value in options.items():
            args.extend(["--" + key, value])
        result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertEqual((self.directory / "review.json").read_bytes(), sealed)

    def test_cli_failure_is_sanitized(self):
        manifest = self.directory / "manifest.json"
        manifest.write_text("SECRET_PROVIDER_BODY")
        args = [
            sys.executable,
            "-m",
            "scripts.review_agent_features",
            "--assembly",
            str(self.directory),
            "--revision",
            REVISION,
            "--account",
            ACCOUNT,
            "--boundary-arn",
            BOUNDARY,
            "--runtime-arn",
            RUNTIME,
            "--chat-role-arn",
            CALLERS["chat_execution"],
            "--job-role-arn",
            CALLERS["job_execution"],
            "--deploy-role-arn",
            DELEGATED["assumeRoleArn"],
            "--execution-role-arn",
            DELEGATED["cloudFormationExecutionRoleArn"],
        ]
        result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("SECRET_PROVIDER_BODY", result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stdout + result.stderr)
        self.assertFalse((self.directory / "review.json").exists())


if __name__ == "__main__":
    unittest.main()
