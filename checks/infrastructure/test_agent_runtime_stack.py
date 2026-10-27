"""Offline exact-scope contracts for the separately commissioned AgentCore runtime."""

import copy
import csv
import dataclasses
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from aws_cdk import Annotations, App, assertions
from aws_cdk import aws_iam as iam

import infrastructure.agent_runtime_stack as runtime_module
from infrastructure.agent_runtime_stack import (
    AgentRuntimeStack,
    RuntimeSettings,
    runtime_synthesis_metadata,
    synthesize_runtime,
)
from infrastructure.runtime_access import runtime_ceiling, runtime_role_arn


def settings():
    return RuntimeSettings(
        account="111111111111",
        region="us-east-1",
        runtime_name="ambient_agent",
        code_bucket="reviewed-code-bucket",
        code_key="operational-runtime/" + "a" * 64 + ".zip",
        code_version="immutable-version-id",
        model_id="amazon.nova-lite-v1:0",
        model_resource_arns=("arn:aws:bedrock:us-east-1::foundation-model/amazon.nova-lite-v1:0",),
        guardrail_id="guardrail123",
        guardrail_version="1",
        signal_bucket="amb-sandbox-signal-uploads",
    )


def ceiling_settings():
    values = dataclasses.asdict(settings())
    values["bucket"] = values.pop("code_bucket")
    for key in ("code_key", "code_version", "model_resource_arns"):
        values.pop(key)
    return values


def test_runtime_is_versioned_codezip_with_bounded_lifecycle(tmp_path):
    app = App(outdir=str(tmp_path / "out"))
    stack = AgentRuntimeStack(app, "runtime", settings())
    template = assertions.Template.from_stack(stack)
    template.resource_count_is("AWS::BedrockAgentCore::Runtime", 1)
    template.resource_count_is("AWS::IAM::Role", 0)
    template.resource_count_is("AWS::IAM::ManagedPolicy", 0)
    template.resource_count_is("AWS::Logs::LogGroup", 0)
    template.has_resource_properties(
        "AWS::BedrockAgentCore::Runtime",
        {
            "AgentRuntimeArtifact": {
                "CodeConfiguration": {
                    "Code": {
                        "S3": {
                            "Bucket": "reviewed-code-bucket",
                            "Prefix": "operational-runtime/" + "a" * 64 + ".zip",
                            "VersionId": "immutable-version-id",
                        }
                    },
                    "EntryPoint": ["app.py"],
                    "Runtime": "PYTHON_3_13",
                }
            },
            "LifecycleConfiguration": {"IdleRuntimeSessionTimeout": 60, "MaxLifetime": 300},
            "EnvironmentVariables": {
                "AMBIENT_AGENT_CONFIG": "/var/task/agent/config.yaml",
                "AGENT_S3_BUCKET_NAME": "amb-sandbox-signal-uploads",
                "OTEL_SDK_DISABLED": "true",
            },
        },
    )
    app.synth()
    properties = json.loads((tmp_path / "out/manifest.json").read_text())["artifacts"][
        stack.artifact_id
    ]["properties"]
    assert "assumeRoleArn" not in properties
    assert "cloudFormationExecutionRoleArn" not in properties


def normalized(document):
    result = json.loads(json.dumps(document))
    for statement in result["Statement"]:
        for key in ("Action", "Resource"):
            if isinstance(statement.get(key), str):
                statement[key] = [statement[key]]
    return result


def test_runtime_uses_only_external_administrator_role():
    template = assertions.Template.from_stack(
        AgentRuntimeStack(App(), "runtime", settings())
    ).to_json()
    assert set(template["Resources"]) == {"Runtime"}
    expected = runtime_role_arn(settings().account, settings().runtime_name)
    assert template["Resources"]["Runtime"]["Properties"]["RoleArn"] == expected
    assert template["Outputs"]["RuntimeRoleArn"]["Value"] == expected


@pytest.mark.parametrize(
    "change",
    [
        {"account": "*"},
        {"region": "us-west-2"},
        {"runtime_name": "../runtime"},
        {"code_bucket": "*"},
        {"code_key": "code/*"},
        {"code_key": "../code.zip"},
        {"code_version": "null"},
        {"guardrail_version": "DRAFT"},
        {"model_resource_arns": ("arn:aws:bedrock:us-east-1::foundation-model/*",)},
        {
            "model_resource_arns": (
                "arn:aws:bedrock:us-west-2::foundation-model/amazon.nova-lite-v1:0",
            )
        },
        {"model_resource_arns": ("arn:aws:bedrock:us-east-1::foundation-model/another-model",)},
        {
            "model_id": "us.anthropic.model:0",
            "model_resource_arns": (
                "arn:aws:bedrock:us-east-1:111111111111:inference-profile/us.anthropic.model:0",
            ),
        },
    ],
)
def test_runtime_rejects_unreviewed_scope(change):
    with pytest.raises(ValueError):
        dataclasses.replace(settings(), **change)


def test_stable_artifact_prefix_read_and_regional_log_discovery():
    grants = {s["Sid"]: s for s in runtime_ceiling(ceiling_settings())["Statement"]}
    assert grants["ReadRuntimeArtifact"]["Action"] == ["s3:GetObjectVersion"]
    assert grants["ReadRuntimeArtifact"]["Condition"]["StringEquals"] == {
        "s3:ResourceAccount": settings().account,
    }
    assert grants["LogDiscovery"]["Action"] == ["logs:DescribeLogGroups"]
    assert grants["LogDiscovery"]["Condition"] == {
        "StringEquals": {"aws:RequestedRegion": "us-east-1"}
    }


def test_admin_ceiling_rejects_unreviewed_model():
    with pytest.raises(ValueError):
        runtime_ceiling({**ceiling_settings(), "model_id": "amazon.another-model"})


def wildcard_allow_contract(document):
    grants = {
        statement["Sid"]: statement
        for statement in document["Statement"]
        if statement["Effect"] == "Allow"
        and any(
            "*" in value
            for value in (
                statement["Resource"]
                if isinstance(statement["Resource"], list)
                else [statement["Resource"]]
            )
        )
    }
    log_prefix = "arn:aws:logs:us-east-1:111111111111:log-group:/aws/bedrock-agentcore/runtimes/ambient_agent-*"
    assert grants == {
        "ReadRuntimeArtifact": {
            "Sid": "ReadRuntimeArtifact",
            "Effect": "Allow",
            "Action": ["s3:GetObjectVersion"],
            "Resource": "arn:aws:s3:::reviewed-code-bucket/operational-runtime/*.zip",
            "Condition": {"StringEquals": {"s3:ResourceAccount": "111111111111"}},
        },
        "RuntimeLogs": {
            "Sid": "RuntimeLogs",
            "Effect": "Allow",
            "Action": [
                "logs:CreateLogGroup",
                "logs:CreateLogStream",
                "logs:DescribeLogStreams",
                "logs:PutLogEvents",
            ],
            "Resource": [log_prefix, log_prefix + ":*"],
        },
        "LogDiscovery": {
            "Sid": "LogDiscovery",
            "Effect": "Allow",
            "Action": ["logs:DescribeLogGroups"],
            "Resource": "*",
            "Condition": {"StringEquals": {"aws:RequestedRegion": "us-east-1"}},
        },
        "RuntimeMetrics": {
            "Sid": "RuntimeMetrics",
            "Effect": "Allow",
            "Action": ["cloudwatch:PutMetricData"],
            "Resource": "*",
            "Condition": {"StringEquals": {"cloudwatch:namespace": "bedrock-agentcore"}},
        },
        "ReadSignalUploads": {
            "Sid": "ReadSignalUploads",
            "Effect": "Allow",
            "Action": ["s3:GetObject"],
            "Resource": "arn:aws:s3:::amb-sandbox-signal-uploads/*",
            "Condition": {"StringEquals": {"s3:ResourceAccount": "111111111111"}},
        },
    }
    assert not any(
        "*" in action
        for statement in document["Statement"]
        if statement["Effect"] == "Allow"
        for action in statement["Action"]
    )


def test_stable_ceiling_wildcard_scope_contract():
    document = runtime_ceiling(ceiling_settings())
    wildcard_allow_contract(document)
    assert [s for s in document["Statement"] if s["Effect"] == "Deny"] == [
        {
            "Sid": "NoAdministrationOrChaining",
            "Effect": "Deny",
            "Action": ["iam:*", "sts:*", "bedrock-agentcore:*"],
            "Resource": "*",
        }
    ]
    assert "s3:VersionId" not in json.dumps(document)


@pytest.mark.parametrize(
    "mutation",
    ["discovery_action", "region", "metric_namespace", "signal_write", "log_scope", "extra_allow"],
)
def test_wildcard_resource_suppression_cannot_conceal_policy_expansion(mutation):
    document = copy.deepcopy(runtime_ceiling(ceiling_settings()))
    grants = {s["Sid"]: s for s in document["Statement"]}
    if mutation == "discovery_action":
        grants["LogDiscovery"]["Action"].append("logs:DeleteLogGroup")
    elif mutation == "region":
        del grants["LogDiscovery"]["Condition"]
    elif mutation == "metric_namespace":
        grants["RuntimeMetrics"]["Condition"]["StringEquals"]["cloudwatch:namespace"] = "*"
    elif mutation == "signal_write":
        grants["ReadSignalUploads"]["Action"].append("s3:PutObject")
    elif mutation == "log_scope":
        grants["RuntimeLogs"]["Resource"] = "*"
    else:
        document["Statement"].append(
            {
                "Sid": "Unreviewed",
                "Effect": "Allow",
                "Action": ["ssm:GetParameter"],
                "Resource": "*",
            }
        )
    with pytest.raises(AssertionError):
        wildcard_allow_contract(document)


def test_runtime_nag_is_enabled_without_iam_exceptions(tmp_path):
    output = tmp_path / "nag"
    synthesize_runtime(settings(), output)
    reports = list(output.glob("*NagReport.csv"))
    assert len(reports) == 1
    with reports[0].open() as stream:
        rows = list(csv.DictReader(stream))
    assert not [row for row in rows if row["Compliance"] in ("Non-Compliant", "Suppressed")]


def test_runtime_suppressions_do_not_cover_other_roles(tmp_path):
    app = App(outdir=str(tmp_path / "out"))
    stack = AgentRuntimeStack(app, "runtime", settings())
    iam.Role(
        stack,
        "UnreviewedRole",
        assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
        inline_policies={
            "Unreviewed": iam.PolicyDocument(
                statements=[iam.PolicyStatement(actions=["ssm:GetParameter"], resources=["*"])]
            )
        },
    )
    app.synth()
    assert any(
        path.endswith("/UnreviewedRole/Resource")
        and entry.get("type") == "aws:cdk:error"
        and "AwsSolutions-IAM5" in entry.get("data", "")
        for path, entry in runtime_synthesis_metadata(tmp_path / "out", stack.artifact_id)
    )


def test_runtime_cli_runs_compliance_gate(tmp_path):
    values = dataclasses.asdict(settings())
    selected = tmp_path / "settings.json"
    selected.write_text(json.dumps(values))
    output = tmp_path / "cli-out"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "infrastructure.agent_runtime_stack",
            "--settings",
            str(selected),
            "--output",
            str(output),
        ],
        cwd=Path(__file__).resolve().parents[2],
        env={
            **os.environ,
            "AWS_EC2_METADATA_DISABLED": "true",
            "AWS_CONFIG_FILE": os.devnull,
            "AWS_SHARED_CREDENTIALS_FILE": os.devnull,
            "AWS_ENDPOINT_URL": "http://127.0.0.1:9",
        },
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert list(output.glob("*NagReport.csv"))


@pytest.mark.parametrize("finding", ["iam", "warning"])
def test_runtime_synthesis_rejects_unreviewed_errors_and_warnings(tmp_path, monkeypatch, finding):
    class UnreviewedStack(AgentRuntimeStack):
        def __init__(self, scope, construct_id, selected):
            super().__init__(scope, construct_id, selected)
            if finding == "warning":
                Annotations.of(self).add_warning("Unreviewed runtime configuration")
            else:
                iam.Role(
                    self,
                    "OtherRole",
                    assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
                    inline_policies={
                        "Other": iam.PolicyDocument(
                            statements=[
                                iam.PolicyStatement(actions=["ssm:GetParameter"], resources=["*"])
                            ]
                        )
                    },
                )

    monkeypatch.setattr(runtime_module, "AgentRuntimeStack", UnreviewedStack)
    with pytest.raises(ValueError, match="unresolved compliance"):
        synthesize_runtime(settings(), tmp_path / finding)


@pytest.mark.parametrize("layout", ["inline", "sidecar", "both"])
def test_serialized_diagnostics_read_both_schema_layouts(tmp_path, layout):
    artifact = {}
    if layout in ("inline", "both"):
        artifact["metadata"] = {"/inline": [{"type": "aws:cdk:error", "data": "error"}]}
    if layout in ("sidecar", "both"):
        artifact["additionalMetadataFile"] = "metadata.json"
        (tmp_path / "metadata.json").write_text(
            json.dumps({"/sidecar": [{"type": "aws:cdk:warning", "data": "warning"}]})
        )
    (tmp_path / "manifest.json").write_text(json.dumps({"artifacts": {"runtime": artifact}}))
    entries = runtime_synthesis_metadata(tmp_path, "runtime")
    assert {path for path, _ in entries} == {
        "inline": {"/inline"},
        "sidecar": {"/sidecar"},
        "both": {"/inline", "/sidecar"},
    }[layout]


@pytest.mark.parametrize(
    "artifact,sidecar",
    [
        ({}, None),
        ({"metadata": None}, None),
        ({"metadata": {"/x": "bad"}}, None),
        ({"metadata": {"/x": [{}]}}, None),
        ({"additionalMetadataFile": "metadata.json"}, None),
        ({"additionalMetadataFile": "metadata.json"}, "not-json"),
        ({"additionalMetadataFile": "metadata.json"}, "[]"),
        ({"additionalMetadataFile": "../metadata.json"}, "{}"),
        ({"additionalMetadataFile": "/metadata.json"}, "{}"),
        ({"additionalMetadataFile": ""}, "{}"),
    ],
)
def test_serialized_diagnostics_fail_closed_on_missing_or_malformed_input(
    tmp_path, artifact, sidecar
):
    (tmp_path / "manifest.json").write_text(json.dumps({"artifacts": {"runtime": artifact}}))
    if sidecar is not None:
        (tmp_path / "metadata.json").write_text(sidecar)
    with pytest.raises(ValueError):
        runtime_synthesis_metadata(tmp_path, "runtime")


def test_serialized_diagnostics_reject_symlinked_parent(tmp_path):
    (tmp_path / "actual").mkdir()
    (tmp_path / "actual/metadata.json").write_text("{}")
    (tmp_path / "linked").symlink_to(tmp_path / "actual", target_is_directory=True)
    (tmp_path / "manifest.json").write_text(
        json.dumps({"artifacts": {"runtime": {"additionalMetadataFile": "linked/metadata.json"}}})
    )
    with pytest.raises(ValueError, match="symlinks"):
        runtime_synthesis_metadata(tmp_path, "runtime")


def test_stable_code_decrypt_scope_is_exact_and_optional():
    baseline = ceiling_settings()
    assert not any("kms:" in json.dumps(v) for v in runtime_ceiling(baseline)["Statement"])
    key = "arn:aws:kms:us-east-1:111111111111:key/12345678-1234-1234-1234-123456789abc"
    for bucket_key in (False, True):
        configured = {**baseline, "code_kms_key_arn": key, "code_bucket_key_enabled": bucket_key}
        actual = runtime_ceiling(configured)["Statement"][-1]
        conditions = {
            "StringEquals": {
                "kms:ViaService": "s3.us-east-1.amazonaws.com",
                "kms:CallerAccount": baseline["account"],
            }
        }
        if bucket_key:
            conditions["StringEquals"]["kms:EncryptionContext:aws:s3:arn"] = (
                "arn:aws:s3:::reviewed-code-bucket"
            )
        else:
            conditions["StringLike"] = {
                "kms:EncryptionContext:aws:s3:arn": "arn:aws:s3:::reviewed-code-bucket/operational-runtime/*.zip"
            }
        assert actual == {
            "Sid": "DecryptRuntimeArtifact",
            "Effect": "Allow",
            "Action": ["kms:Decrypt"],
            "Resource": key,
            "Condition": conditions,
        }
    for invalid in (
        key.replace("us-east-1", "us-west-2"),
        key.replace("111111111111", "222222222222"),
        "alias/aws/s3",
        "*",
    ):
        with pytest.raises(ValueError):
            runtime_ceiling({**baseline, "code_kms_key_arn": invalid})
