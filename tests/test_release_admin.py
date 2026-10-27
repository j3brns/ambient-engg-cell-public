"""Admin-owned runtime ceilings are immutable prerequisites of release packets."""

import base64
import copy
import json
import tempfile
import unittest
from pathlib import Path

from infrastructure.runtime_access import (
    runtime_boundary_arn,
    runtime_ceiling,
    runtime_role_arn,
    runtime_trust,
)
from scripts import release_packet as packet
from scripts.release_settings import (
    ADMIN_STACK,
    SLR_NAME,
    SLR_POLICY,
    SLR_SERVICE,
    ceiling_config,
    check_admin_snapshot,
    check_runtime_ownership,
)
from tests.test_agent_features_review import (
    ACCOUNT,
    BOUNDARY,
    CALLERS,
    REVISION,
    RUNTIME,
    write_assembly,
)


def admin_fixture(config, runtime):
    settings = ceiling_config(config, runtime)
    account, name = config["account"], config["runtime_name"]
    role_arn, boundary = runtime_role_arn(account, name), runtime_boundary_arn(account, name)
    document = runtime_ceiling(settings)
    role = {
        "role_id": "AROARUNTIME",
        "path": "/ambient-agent-runtime/",
        "trust": runtime_trust(settings),
        "boundary": boundary,
        "attached": [],
        "inline": {"RuntimeAccess": document},
    }
    path = f"/aws-service-role/{SLR_SERVICE}/"
    slr_arn = f"arn:aws:iam::{account}:role{path}{SLR_NAME}"
    trust = {
        "Version": "2012-10-17",
        "Statement": [
            {"Effect": "Allow", "Principal": {"Service": SLR_SERVICE}, "Action": "sts:AssumeRole"}
        ],
    }
    slr = {
        "role_id": "AROASERVICELINKED",
        "path": path,
        "trust": trust,
        "boundary": None,
        "attached": [SLR_POLICY],
        "inline": {},
    }
    resources = {
        "RuntimeRole": {
            "Type": "AWS::IAM::Role",
            "Properties": {
                "RoleName": role_arn.rsplit("/", 1)[-1],
                "Path": "/ambient-agent-runtime/",
                "AssumeRolePolicyDocument": runtime_trust(settings),
                "PermissionsBoundary": {"Ref": "RuntimeBoundary"},
                "Policies": [{"PolicyName": "RuntimeAccess", "PolicyDocument": document}],
            },
        },
        "RuntimeBoundary": {
            "Type": "AWS::IAM::ManagedPolicy",
            "Properties": {"PolicyDocument": document},
        },
        "RuntimeIdentityServiceRole": {
            "Type": "AWS::IAM::ServiceLinkedRole",
            "Properties": {"AWSServiceName": SLR_SERVICE},
        },
    }
    for value in resources.values():
        value.update(DeletionPolicy="Retain", UpdateReplacePolicy="Retain")
    physical = {
        "RuntimeRole": role_arn.rsplit("/", 1)[-1],
        "RuntimeBoundary": boundary,
        "RuntimeIdentityServiceRole": SLR_NAME,
    }
    for index in range(4):
        for kind in ("Role", "ManagedPolicy"):
            logical = f"CI{index}{kind}"
            resources[logical] = {"Type": "AWS::IAM::" + kind, "Properties": {}}
            physical[logical] = (
                f"arn:aws:iam::{account}:policy/ambient-release/{logical}"
                if kind == "ManagedPolicy"
                else logical
            )
    rows = [
        {"logical_id": key, "physical_id": physical[key], "type": value["Type"]}
        for key, value in resources.items()
    ]
    authorization = {
        "schema": 1,
        "account": account,
        "roles": {role_arn: role, slr_arn: slr},
        "policies": {
            boundary: {"version": "v1", "document": document},
            SLR_POLICY: {"version": "v1", "document": {"Version": "2012-10-17", "Statement": []}},
        },
    }
    for index in range(4):
        arn = f"arn:aws:iam::{account}:role/ambient-release/CI{index}Role"
        policy = physical[f"CI{index}ManagedPolicy"]
        authorization["roles"][arn] = {
            "role_id": f"AROACI{index}",
            "path": "/ambient-release/",
            "trust": {"Version": "2012-10-17", "Statement": []},
            "boundary": policy,
            "attached": [],
            "inline": {},
        }
        authorization["policies"][policy] = {
            "version": "v1",
            "document": {"Version": "2012-10-17", "Statement": []},
        }
    return {"Resources": resources}, rows, authorization


class AdminPacketTests(unittest.TestCase):
    def setUp(self):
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
        self.template, self.rows, self.authorization = admin_fixture(self.config, self.runtime)

    def write_packet(self, directory):
        (directory / "inputs").mkdir(exist_ok=True)
        (directory / "inputs/admin.json").write_text(json.dumps(self.template))
        (directory / "inputs/auth.json").write_text(json.dumps(self.authorization))
        return {
            "config": self.config,
            "runtime": self.runtime,
            "snapshots": {
                ADMIN_STACK: {
                    "template": "inputs/admin.json",
                    "authorization": "inputs/auth.json",
                    "resources": self.rows,
                    "role_ids": {
                        arn: value["role_id"] for arn, value in self.authorization["roles"].items()
                    },
                }
            },
        }

    def test_live_admin_policy_and_template_match_frozen_runtime_scope(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            packet = self.write_packet(directory)
            check_admin_snapshot(directory, packet)
            for key, value in (
                ("model_id", "amazon.nova-pro-v1:0"),
                ("guardrail_id", "other"),
                ("guardrail_version", "2"),
            ):
                with self.subTest(key=key):
                    changed = copy.deepcopy(packet)
                    changed["config"][key] = value
                    with self.assertRaises(ValueError):
                        check_admin_snapshot(directory, changed)
            changed = copy.deepcopy(packet)
            changed["runtime"]["signal_bucket"] = "other-bucket"
            with self.assertRaises(ValueError):
                check_admin_snapshot(directory, changed)

    def test_encryption_change_requires_a_new_admin_ceiling(self):
        with tempfile.TemporaryDirectory() as temporary:
            packet = self.write_packet(Path(temporary))
            packet["runtime"]["code_encryption"].update(
                algorithm="aws:kms",
                key_manager="AWS",
                key_arn=f"arn:aws:kms:us-east-1:{self.config['account']}:key/12345678-1234-1234-1234-123456789abc",
            )
            with self.assertRaises(ValueError):
                check_admin_snapshot(Path(temporary), packet)

    def test_role_or_boundary_change_is_not_accepted_as_new_baseline(self):
        account, name = self.config["account"], self.config["runtime_name"]
        arn, boundary = runtime_role_arn(account, name), runtime_boundary_arn(account, name)
        original = copy.deepcopy(self.authorization)
        changes = [
            lambda auth: auth["roles"][arn]["inline"].clear(),
            lambda auth: auth["roles"][arn].update(boundary=None),
            lambda auth: auth["roles"][arn]["trust"].update(Statement=[]),
            lambda auth: auth["policies"][boundary]["document"].update(Statement=[]),
        ]
        with tempfile.TemporaryDirectory() as temporary:
            for change in changes:
                self.authorization = copy.deepcopy(original)
                change(self.authorization)
                packet = self.write_packet(Path(temporary))
                with self.assertRaises(ValueError):
                    check_admin_snapshot(Path(temporary), packet)

    def test_admin_requires_retained_identity_service_role(self):
        with tempfile.TemporaryDirectory() as temporary:
            self.template["Resources"]["RuntimeIdentityServiceRole"]["DeletionPolicy"] = "Delete"
            packet = self.write_packet(Path(temporary))
            with self.assertRaises(ValueError):
                check_admin_snapshot(Path(temporary), packet)

    def test_runtime_stack_cannot_own_iam_or_an_arbitrary_role(self):
        role = runtime_role_arn(self.config["account"], self.config["runtime_name"])
        template = {
            "Resources": {
                "Runtime": {
                    "Type": "AWS::BedrockAgentCore::Runtime",
                    "Properties": {"RoleArn": role},
                }
            }
        }
        rows = [{"logical_id": "Runtime", "type": "AWS::BedrockAgentCore::Runtime"}]
        check_runtime_ownership(template, rows, self.config)
        template["Resources"]["Role"] = {"Type": "AWS::IAM::Role"}
        with self.assertRaises(ValueError):
            check_runtime_ownership(template, rows, self.config)
        del template["Resources"]["Role"]
        template["Resources"]["Runtime"]["Properties"]["RoleArn"] = "other"
        with self.assertRaises(ValueError):
            check_runtime_ownership(template, rows, self.config)


class CloudFixture:
    def __init__(self, root, runtime_present=True):
        from tests.test_release_packet import config, runtime_fixture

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

        self.resource_rows["amb-sandbox-MultiAgent"].append(
            {
                "LogicalResourceId": "SignalBucket",
                "ResourceType": "AWS::S3::Bucket",
                "PhysicalResourceId": self.code["signal_bucket"],
            }
        )
        self.configure_admin(config())

    def configure_admin(self, configuration):
        runtime = {
            **self.code,
            "code_encryption": {
                "algorithm": "AES256",
                "key_arn": None,
                "key_manager": None,
                "bucket_key_enabled": False,
            },
        }
        template, rows, self.admin_auth = admin_fixture(configuration, runtime)
        self.templates[ADMIN_STACK] = template
        self.outputs[ADMIN_STACK] = {}
        self.resource_rows[ADMIN_STACK] = [
            {
                "LogicalResourceId": item["logical_id"],
                "PhysicalResourceId": item["physical_id"],
                "ResourceType": item["type"],
            }
            for item in rows
        ]
        for arn, value in self.admin_auth["roles"].items():
            self.roles[arn.rsplit("/", 1)[-1]] = {"Arn": arn, "RoleId": value["role_id"]}
        role = runtime_role_arn(configuration["account"], configuration["runtime_name"])
        self.templates[packet.RUNTIME_STACK]["Resources"]["Runtime"]["Properties"]["RoleArn"] = role
        self.outputs[packet.RUNTIME_STACK]["RuntimeRoleArn"] = role
        self.resource_rows[packet.RUNTIME_STACK] = [
            {
                "LogicalResourceId": "Runtime",
                "ResourceType": "AWS::BedrockAgentCore::Runtime",
                "PhysicalResourceId": RUNTIME,
            }
        ]

    def client(self, name):
        self.calls.append(name)
        return self

    def describe_stacks(self, StackName):
        from tests.test_release_packet import AwsError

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
            "roleArn": self.outputs[packet.RUNTIME_STACK]["RuntimeRoleArn"],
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


if __name__ == "__main__":
    unittest.main()
