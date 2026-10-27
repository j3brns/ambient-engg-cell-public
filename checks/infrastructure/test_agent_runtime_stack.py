"""Offline exact-scope contracts for the separately commissioned AgentCore runtime."""

import dataclasses
import json

import pytest
from aws_cdk import App, assertions

from infrastructure.agent_runtime_stack import AgentRuntimeStack, RuntimeSettings, runtime_policy


def settings():
    return RuntimeSettings(
        account="111111111111",
        region="us-east-1",
        runtime_name="ambient_agent",
        code_bucket="reviewed-code-bucket",
        code_key="agents/deadbeef/runtime.zip",
        code_version="immutable-version-id",
        model_id="amazon.nova-lite-v1:0",
        model_resource_arns=("arn:aws:bedrock:us-east-1::foundation-model/amazon.nova-lite-v1:0",),
        guardrail_id="guardrail123",
        guardrail_version="1",
        signal_bucket="amb-sandbox-signal-uploads",
    )


def test_runtime_is_versioned_codezip_with_bounded_lifecycle(tmp_path):
    app = App(outdir=str(tmp_path / "out"))
    stack = AgentRuntimeStack(app, "runtime", settings())
    template = assertions.Template.from_stack(stack)
    template.resource_count_is("AWS::BedrockAgentCore::Runtime", 1)
    template.resource_count_is("AWS::IAM::Role", 1)
    template.resource_count_is("AWS::IAM::ManagedPolicy", 1)
    template.resource_count_is("AWS::Logs::LogGroup", 0)
    template.has_resource_properties(
        "AWS::BedrockAgentCore::Runtime",
        {
            "AgentRuntimeArtifact": {
                "CodeConfiguration": {
                    "Code": {
                        "S3": {
                            "Bucket": "reviewed-code-bucket",
                            "Prefix": "agents/deadbeef/runtime.zip",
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


def test_runtime_role_ceiling_matches_scoped_grants_and_service_trust():
    document = runtime_policy(settings())
    template = assertions.Template.from_stack(AgentRuntimeStack(App(), "runtime", settings()))
    role = next(iter(template.find_resources("AWS::IAM::Role").values()))["Properties"]
    assert "PermissionsBoundary" in role
    assert normalized(role["Policies"][0]["PolicyDocument"]) == normalized(document)
    trust = role["AssumeRolePolicyDocument"]["Statement"][0]
    assert trust["Principal"] == {"Service": "bedrock-agentcore.amazonaws.com"}
    assert trust["Condition"] == {
        "StringEquals": {"aws:SourceAccount": "111111111111"},
        "ArnLike": {
            "aws:SourceArn": "arn:aws:bedrock-agentcore:us-east-1:111111111111:runtime/ambient_agent-*"
        },
    }
    grants = {s["Sid"]: s for s in document["Statement"]}
    assert grants["SelectedModel"]["Resource"] == list(settings().model_resource_arns)
    assert grants["SelectedModel"]["Condition"] == {
        "StringEquals": {"bedrock:GuardrailIdentifier": settings().guardrail_arn + ":1"}
    }
    assert grants["SelectedGuardrail"]["Resource"] == settings().guardrail_arn
    assert grants["ReadSignalUploads"]["Action"] == ["s3:GetObject"]
    assert grants["RuntimeMetrics"]["Condition"] == {
        "StringEquals": {"cloudwatch:namespace": "bedrock-agentcore"}
    }
    assert grants["ReadSignalUploads"]["Resource"] == "arn:aws:s3:::amb-sandbox-signal-uploads/*"
    assert (
        grants["ReadRuntimeArtifact"]["Resource"]
        == "arn:aws:s3:::reviewed-code-bucket/agents/deadbeef/runtime.zip"
    )
    assert all(
        not any(
            action.startswith(("iam:", "sts:", "bedrock-agentcore:"))
            for action in statement["Action"]
        )
        for statement in document["Statement"]
        if statement["Effect"] == "Allow"
    )
    assert all("s3:PutObject" not in s["Action"] for s in document["Statement"])
    assert len(json.dumps(document, separators=(",", ":"))) < 6144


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


def test_runtime_artifact_read_is_exact_version_and_log_discovery_is_regional():
    grants = {s["Sid"]: s for s in runtime_policy(settings())["Statement"]}
    assert grants["ReadRuntimeArtifact"]["Action"] == ["s3:GetObjectVersion"]
    assert grants["ReadRuntimeArtifact"]["Condition"]["StringEquals"] == {
        "s3:ResourceAccount": settings().account,
        "s3:VersionId": settings().code_version,
    }
    assert grants["LogDiscovery"]["Action"] == ["logs:DescribeLogGroups"]
    assert grants["LogDiscovery"]["Condition"] == {
        "StringEquals": {"aws:RequestedRegion": "us-east-1"}
    }


def test_runtime_policy_size_is_checked_before_synthesis():
    model = "amazon." + "a" * 6100
    oversized = dataclasses.replace(
        settings(),
        model_id=model,
        model_resource_arns=(f"arn:aws:bedrock:us-east-1::foundation-model/{model}",),
    )
    with pytest.raises(ValueError, match="managed-policy size"):
        runtime_policy(oversized)
