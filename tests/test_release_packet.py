"""Source-bound release packets reject tampering before cloud planning."""

import base64
import hashlib
import json
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

from scripts import release_packet as packet
from scripts import release_prepare as prepare
from tests.test_agent_features_review import (
    ACCOUNT,
    BOUNDARY,
    CALLERS,
    DELEGATED,
    REVISION,
    ROOT,
    RUNTIME,
    write_assembly,
)


class AwsError(Exception):
    def __init__(self, code, message=""):
        self.response = {"Error": {"Code": code, "Message": message}}


def config():
    data = json.loads((ROOT / "config/operational-release.example.json").read_text())
    data.update(
        application_boundary_arn=BOUNDARY,
        deploy_role_arn=DELEGATED["assumeRoleArn"],
        execution_role_arn=DELEGATED["cloudFormationExecutionRoleArn"],
        runtime_name="ambient_agent",
    )
    return data


def runtime_fixture(directory, revision, settings, snapshots):
    output = directory / "inputs/runtime-package"
    output.mkdir(parents=True)
    files = {"app.py": b"# fixture\n", "agent/config.yaml": b"# fixture configuration\n"}
    with zipfile.ZipFile(output / "runtime.zip", "w") as archive:
        for name, content in files.items():
            archive.writestr(zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0)), content)
    digest = packet.digest(output / "runtime.zip")
    review = {
        "source_revision": revision,
        "runtime": "PYTHON_3_13",
        "architecture": "arm64",
        "model_id": settings["model_id"],
        "guardrail_arn": f"arn:aws:bedrock:us-east-1:{ACCOUNT}:guardrail/{settings['guardrail_id']}",
        "guardrail_version": "1",
        "max_output_tokens": 512,
        "max_iterations": 3,
        "tools": ["human_input", "s3_list", "s3_reader", "text_inspection"],
        "uploaded": False,
        "zip_sha256": digest,
        "files": {name: hashlib.sha256(value).hexdigest() for name, value in files.items()},
    }
    (output / "review.json").write_bytes(packet.canonical(review))
    return {
        "package": "inputs/runtime-package/runtime.zip",
        "review": "inputs/runtime-package/review.json",
        "zip_sha256": digest,
        "code_bucket": f"cdk-hnb659fds-assets-{ACCOUNT}-us-east-1",
        "code_key": f"operational-runtime/{digest}.zip",
        "signal_bucket": "amb-sandbox-signal-fixture",
    }


class CloudFixture:
    def __init__(self, root, runtime_present=True):
        self.calls = []
        self.runtime_present = runtime_present
        self.ready = True
        self.checksum_ok = True
        self.code = runtime_fixture(root / "sample", REVISION, config(), {})
        assembly = root / "fixture"
        assembly.mkdir()
        write_assembly(assembly)
        self.templates = {
            name: json.loads((assembly / f"{name}.template.json").read_text())
            for name in packet.STACKS[1:]
        }
        self.templates["CDKToolkit"] = {
            "Resources": {
                "SandboxApplicationBoundary": {
                    "Type": "AWS::IAM::ManagedPolicy",
                    "Properties": {"PolicyDocument": {"Version": "2012-10-17", "Statement": []}},
                }
            }
        }
        self.runtime_artifact = {
            "codeConfiguration": {
                "runtime": "PYTHON_3_13",
                "entryPoint": ["app.py"],
                "code": {
                    "s3": {
                        "bucket": self.code["code_bucket"],
                        "prefix": self.code["code_key"],
                        "versionId": "version1",
                    }
                },
            }
        }
        self.templates[packet.RUNTIME_STACK] = {
            "Resources": {
                "Runtime": {
                    "Type": "AWS::BedrockAgentCore::Runtime",
                    "Properties": {
                        "AgentRuntimeArtifact": {
                            "CodeConfiguration": {
                                "Runtime": "PYTHON_3_13",
                                "EntryPoint": ["app.py"],
                                "Code": {
                                    "S3": {
                                        "Bucket": self.code["code_bucket"],
                                        "Prefix": self.code["code_key"],
                                        "ServerSideEncryption": "AES256",
                                        "VersionId": "version1",
                                    }
                                },
                            }
                        }
                    },
                }
            }
        }
        self.roles = {
            arn.rsplit("/", 1)[-1]: {
                "Arn": arn,
                "RoleId": "AROA" + str(i),
                "PermissionsBoundary": {"PermissionsBoundaryArn": BOUNDARY},
            }
            for i, arn in enumerate(CALLERS.values())
        }
        self.outputs = {
            "CDKToolkit": {},
            "amb-sandbox": {},
            "amb-sandbox-MultiAgent": {"SignalUploadsBucketName": self.code["signal_bucket"]},
            packet.RUNTIME_STACK: {
                "AgentRuntimeArn": RUNTIME,
                "AgentRuntimeId": RUNTIME.rsplit("/", 1)[-1],
            },
        }
        self.resource_rows = {name: [] for name in (*packet.STACKS, packet.RUNTIME_STACK)}
        self.resource_rows["CDKToolkit"] = [
            {
                "LogicalResourceId": "StagingBucket",
                "ResourceType": "AWS::S3::Bucket",
                "PhysicalResourceId": self.code["code_bucket"],
            }
        ]
        for kind, name in (
            ("chat_execution", "amb-sandbox-chat-execution"),
            ("job_execution", "amb-sandbox-job-execution"),
        ):
            self.resource_rows["amb-sandbox-MultiAgent"].extend(
                [
                    {
                        "LogicalResourceId": kind,
                        "ResourceType": "AWS::Lambda::Function",
                        "PhysicalResourceId": name,
                    },
                    {
                        "LogicalResourceId": kind + "Role",
                        "ResourceType": "AWS::IAM::Role",
                        "PhysicalResourceId": CALLERS[kind].rsplit("/", 1)[-1],
                    },
                ]
            )

    def client(self, name):
        self.calls.append(name)
        return self

    def describe_stacks(self, StackName):
        name = StackName.split("/")[1] if StackName.startswith("arn:") else StackName
        if name == packet.RUNTIME_STACK and not self.runtime_present:
            raise AwsError("ValidationError", "Stack does not exist")
        return {
            "Stacks": [
                {
                    "StackId": f"arn:aws:cloudformation:us-east-1:{ACCOUNT}:stack/{name}/stack-id",
                    "StackStatus": "CREATE_COMPLETE",
                    "Parameters": [{"ParameterKey": "Keep", "ParameterValue": "original"}],
                    "Outputs": [
                        {"OutputKey": k, "OutputValue": v} for k, v in self.outputs[name].items()
                    ],
                }
            ]
        }

    def get_template(self, StackName, TemplateStage):
        return {"TemplateBody": self.templates[StackName.split("/")[1]]}

    def get_paginator(self, name):
        if name != "list_stack_resources":
            raise AssertionError("Unexpected AWS operation")
        return self

    def paginate(self, StackName):
        rows = self.resource_rows[StackName.split("/")[1]]
        return [{"StackResourceSummaries": rows[:1]}, {"StackResourceSummaries": rows[1:]}]

    def get_role(self, RoleName):
        if RoleName == "AWSServiceRoleForBedrockAgentCoreRuntimeIdentity":
            raise AwsError("NoSuchEntity")
        return {"Role": self.roles[RoleName]}

    def get_function_configuration(self, FunctionName):
        kind = "chat_execution" if FunctionName.endswith("chat-execution") else "job_execution"
        return {"Role": CALLERS[kind]}

    def get_agent_runtime(self, agentRuntimeId):
        return {
            "agentRuntimeArn": RUNTIME,
            "agentRuntimeName": "ambient_agent",
            "agentRuntimeVersion": "1",
            "status": "READY" if self.ready else "CREATING",
            "roleArn": f"arn:aws:iam::{ACCOUNT}:role/runtime",
            "agentRuntimeArtifact": self.runtime_artifact,
        }

    def get_agent_runtime_endpoint(self, **kwargs):
        return {
            "status": "READY",
            "liveVersion": "1",
            "targetVersion": "1",
            "name": "DEFAULT",
            "agentRuntimeArn": RUNTIME,
            "agentRuntimeEndpointArn": RUNTIME + "/runtime-endpoint/DEFAULT",
        }

    def get_bucket_encryption(self, **kwargs):
        return {
            "ServerSideEncryptionConfiguration": {
                "Rules": [{"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}]
            }
        }

    def head_object(self, **kwargs):
        assert kwargs["ExpectedBucketOwner"] == ACCOUNT and kwargs["ChecksumMode"] == "ENABLED"
        return {
            "ServerSideEncryption": "AES256",
            "VersionId": "version1",
            "ChecksumSHA256": base64.b64encode(bytes.fromhex(self.code["zip_sha256"])).decode()
            if self.checksum_ok
            else "wrong",
            "ContentLength": self.package_path.stat().st_size,
        }


def application_fixture(directory, config, runtime):
    output = directory / "inputs/assembly"
    output.mkdir()
    write_assembly(output)
    return output


class ReleasePacketTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.cloud = CloudFixture(self.root)
        self.cloud.package_path = self.root / "sample/inputs/runtime-package/runtime.zip"
        self.report = Mock()

        def authorization(directory, name, resources, config, clients):
            relative = f"inputs/snapshots/{name}-authorization.json"
            prepare.write_json(
                directory / relative,
                {"schema": 1, "account": ACCOUNT, "roles": {}, "policies": {}},
            )
            return relative

        self.authorizations = patch.object(
            prepare, "write_authorization", side_effect=authorization
        )
        self.authorizations.start()
        self.addCleanup(self.authorizations.stop)

    def prepare(self, stage="runtime", **kwargs):
        directory = self.root / "packet"
        with (
            patch.object(packet, "require_source"),
            patch.object(prepare, "runtime_package", side_effect=runtime_fixture),
            patch.object(prepare, "build_application", side_effect=application_fixture),
            patch.object(prepare, "verify_runtime_template"),
        ):
            result = packet.prepare(
                directory,
                REVISION,
                kwargs.get("config", config()),
                stage,
                self.cloud.client,
                self.report,
            )
        return directory, result

    def test_runtime_packet_reuses_snapshot_source_and_immutable_inventory(self):
        self.cloud.runtime_present = False
        directory, result = self.prepare()
        approved = packet.digest(directory / "packet.json")
        self.assertEqual(packet.verify_packet(directory, REVISION, approved, "runtime"), result)
        self.assertNotIn(packet.RUNTIME_STACK, result["snapshots"])
        self.assertFalse(result["runtime_identity_service_role_present"])
        self.assertEqual(
            result["snapshots"]["amb-sandbox"]["parameters"][0]["ParameterValue"], "original"
        )
        (directory / "plan.json").write_text("mutable result")
        (directory / "report.json").write_text("mutable result")
        packet.verify_packet(directory, REVISION, approved, "runtime")
        (directory / result["runtime"]["package"]).write_bytes(b"tampered")
        with self.assertRaises(ValueError):
            packet.verify_packet(directory, REVISION, approved, "runtime")

    def test_existing_runtime_snapshot_is_retained(self):
        self.cloud.resource_rows[packet.RUNTIME_STACK].append(
            {"ResourceStatus": "DELETE_COMPLETE", "ResourceType": "AWS::IAM::Role"}
        )
        directory, result = self.prepare()
        snapshot = result["snapshots"][packet.RUNTIME_STACK]
        self.assertEqual(snapshot["resources"], [])
        prepare.write_json(directory / snapshot["authorization"], {"roles": {}, "policies": {}})
        with self.assertRaisesRegex(ValueError, "Malformed authorization snapshot"):
            packet.check_snapshot(directory, packet.RUNTIME_STACK, snapshot, ACCOUNT)

    def test_endpoint_identity_is_bound_to_default_runtime(self):
        snapshot = {"outputs": {"AgentRuntimeArn": RUNTIME}}
        inputs = {"snapshots": {packet.RUNTIME_STACK: snapshot}}
        for key in self.cloud.get_agent_runtime_endpoint():
            endpoint = self.cloud.get_agent_runtime_endpoint()
            endpoint[key] = "wrong"
            with patch.object(self.cloud, "get_agent_runtime_endpoint", return_value=endpoint):
                with self.assertRaises(ValueError):
                    prepare.ready_runtime(config(), inputs, self.cloud.client)

    def test_application_discovers_actual_runtime_role_ids_and_preserves_base(self):
        directory, result = self.prepare("application")
        self.assertEqual(result["runtime"]["arn"], RUNTIME)
        self.assertEqual(result["runtime"]["callers"], CALLERS)
        self.assertEqual(set(result["runtime"]["caller_role_ids"]), set(CALLERS))
        self.assertEqual(result["runtime"]["code_version"], "version1")
        before = json.loads(
            (directory / result["snapshots"]["amb-sandbox"]["template"]).read_text()
        )
        after = json.loads((directory / result["templates"]["amb-sandbox"]).read_text())
        self.assertEqual(before, after)
        packet.verify_packet(
            directory, REVISION, packet.digest(directory / "packet.json"), "application"
        )

    def test_wrong_stage_source_digest_and_packet_bytes_rejected(self):
        directory, _ = self.prepare()
        approved = packet.digest(directory / "packet.json")
        for revision, digest, stage in (
            ("b" * 40, approved, "runtime"),
            (REVISION, "0" * 64, "runtime"),
            (REVISION, approved, "application"),
        ):
            with self.subTest(stage=stage), self.assertRaises(ValueError):
                packet.verify_packet(directory, revision, digest, stage)
        (directory / "packet.json").write_text("{}")
        with self.assertRaises(ValueError):
            packet.verify_packet(directory, REVISION, approved, "runtime")

    def test_extra_inputs_and_symlinks_rejected(self):
        directory, result = self.prepare()
        approved = packet.digest(directory / "packet.json")
        extra = directory / "inputs/unreviewed.txt"
        extra.write_text("unreviewed")
        with self.assertRaises(ValueError):
            packet.verify_packet(directory, REVISION, approved, "runtime")
        extra.unlink()
        source = directory / result["runtime"]["package"]
        source.rename(self.root / "outside.zip")
        source.symlink_to(self.root / "outside.zip")
        with self.assertRaises(ValueError):
            packet.verify_packet(directory, REVISION, approved, "runtime")
        link = self.root / "linked"
        link.symlink_to(directory, target_is_directory=True)
        with self.assertRaises(ValueError):
            packet.verify_packet(link, REVISION, approved, "runtime")

    def test_config_rejects_credentials_and_unknown_nested_fields(self):
        cases = [
            lambda c: c.update(AWS_SECRET_ACCESS_KEY="secret"),
            lambda c: c["application_config"].update(environment_variables={"TOKEN": "secret"}),
            lambda c: c["application_config"]["monitoring"].update(password="secret"),
            lambda c: c["application_config"]["cognito"].update(token="secret"),
            lambda c: c.update(region="us-west-2"),
            lambda c: c.update(model_id="us.anthropic.claude"),
            lambda c: c.update(account="*"),
        ]
        for mutate in cases:
            with self.subTest(mutate=mutate):
                value = config()
                mutate(value)
                with self.assertRaises(ValueError):
                    packet.prepare(
                        self.root / "bad",
                        REVISION,
                        value,
                        "runtime",
                        self.cloud.client,
                        self.report,
                    )
                self.assertEqual(self.cloud.calls, [])
        packet.validate_config(
            json.loads((ROOT / "config/operational-release.example.json").read_text())
        )

    def test_runtime_not_ready_and_object_mismatch_fail_closed(self):
        self.cloud.ready = False
        with self.assertRaises(ValueError):
            self.prepare("application")
        self.assertFalse((self.root / "packet/packet.json").exists())
        self.cloud.ready = True
        self.cloud.checksum_ok = False
        with (
            patch.object(packet, "require_source"),
            patch.object(prepare, "runtime_package", side_effect=runtime_fixture),
        ):
            with self.assertRaises(ValueError):
                packet.prepare(
                    self.root / "second",
                    REVISION,
                    config(),
                    "application",
                    self.cloud.client,
                    self.report,
                )
        self.assertFalse((self.root / "second/packet.json").exists())

    def test_changed_base_fails_preparation(self):
        def changed(directory, config, runtime):
            out = application_fixture(directory, config, runtime)
            path = out / "amb-sandbox.template.json"
            value = json.loads(path.read_text())
            value["Description"] = "unapproved base change"
            path.write_text(json.dumps(value))
            return out

        with (
            patch.object(packet, "require_source"),
            patch.object(prepare, "runtime_package", side_effect=runtime_fixture),
            patch.object(prepare, "build_application", side_effect=changed),
            patch.object(prepare, "verify_runtime_template"),
        ):
            with self.assertRaises(ValueError):
                packet.prepare(
                    self.root / "packet",
                    REVISION,
                    config(),
                    "application",
                    self.cloud.client,
                    self.report,
                )
        self.assertFalse((self.root / "packet/packet.json").exists())

    def test_wrong_live_runtime_arn_cannot_be_supplied_as_config(self):
        self.cloud.outputs[packet.RUNTIME_STACK]["AgentRuntimeArn"] = RUNTIME.replace(
            "abcdefghij", "0123456789"
        )
        with self.assertRaises(ValueError):
            self.prepare("application")

    def test_prepare_requires_clean_exact_git_source(self):
        repo = self.root / "git"
        repo.mkdir()
        for args in (
            ["init", "-q"],
            ["config", "user.email", "test@example.invalid"],
            ["config", "user.name", "Test"],
        ):
            subprocess.run(["git", *args], cwd=repo, check=True)
        (repo / "source.txt").write_text("source")
        subprocess.run(["git", "add", "."], cwd=repo, check=True)
        subprocess.run(["git", "commit", "-qm", "fixture"], cwd=repo, check=True)
        revision = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=repo, text=True
        ).strip()
        with patch.object(packet, "ROOT", repo):
            packet.require_source(revision)
            with self.assertRaises(ValueError):
                packet.require_source(REVISION)
            (repo / "source.txt").write_text("dirty")
            with self.assertRaises(ValueError):
                packet.require_source(revision)


if __name__ == "__main__":
    unittest.main()
