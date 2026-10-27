"""Explicit-input AgentCore CodeZip stack; synthesis never publishes or invokes."""

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path

from aws_cdk import App, Aspects, CfnOutput, CliCredentialsStackSynthesizer, Environment, Stack
from aws_cdk import aws_bedrockagentcore as agentcore
from aws_cdk import aws_iam as iam
from aws_cdk.cx_api import CloudAssembly
from cdk_nag import AwsSolutionsChecks, NagSuppressions
from constructs import Construct


@dataclass(frozen=True)
class RuntimeSettings:
    account: str
    region: str
    runtime_name: str
    code_bucket: str
    code_key: str
    code_version: str
    model_id: str
    model_resource_arns: tuple[str, ...]
    guardrail_id: str
    guardrail_version: str
    signal_bucket: str
    code_kms_key_arn: str | None = None
    code_bucket_key_enabled: bool = False

    def __post_init__(self):
        if not re.fullmatch(r"[0-9]{12}", self.account) or self.region != "us-east-1":
            raise ValueError("Explicit reviewed account and us-east-1 are required")
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,47}", self.runtime_name):
            raise ValueError("Invalid AgentCore runtime name")
        for bucket in (self.code_bucket, self.signal_bucket):
            if not re.fullmatch(r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", bucket):
                raise ValueError("Exact S3 bucket names are required")
        if not re.fullmatch(r"[A-Za-z0-9._/-]{1,1024}", self.code_key) or ".." in self.code_key:
            raise ValueError("Exact source object key is required")
        if (
            not re.fullmatch(r"[A-Za-z0-9._~+/=-]{1,1024}", self.code_version)
            or self.code_version == "null"
        ):
            raise ValueError("A versioned source object is required")
        if not re.fullmatch(r"[a-z0-9]{1,64}", self.guardrail_id):
            raise ValueError("Exact guardrail ID is required")
        if not re.fullmatch(r"[1-9][0-9]*", self.guardrail_version):
            raise ValueError("A published guardrail version is required")
        self._validate_code_encryption()
        self._validate_models()

    def _validate_code_encryption(self):
        if type(self.code_bucket_key_enabled) is not bool:
            raise ValueError("Bucket key setting must be explicit boolean")
        if self.code_kms_key_arn is None:
            if self.code_bucket_key_enabled:
                raise ValueError("Bucket key requires an exact KMS key")
        elif not re.fullmatch(
            rf"arn:aws:kms:{self.region}:{self.account}:key/[0-9a-f]{{8}}-(?:[0-9a-f]{{4}}-){{3}}[0-9a-f]{{12}}",
            self.code_kms_key_arn,
        ):
            raise ValueError("Exact same-account regional KMS key ARN required")

    def _validate_models(self):
        if not re.fullmatch(r"[A-Za-z0-9._:-]+", self.model_id):
            raise ValueError("Exact model identifier is required")
        if not self.model_resource_arns or len(set(self.model_resource_arns)) != len(
            self.model_resource_arns
        ):
            raise ValueError("An explicit unique model resource inventory is required")
        model_suffix = self.model_id.removeprefix("us.")
        for arn in self.model_resource_arns:
            foundation = re.fullmatch(
                r"arn:aws:bedrock:(us-east-1|us-east-2|us-west-2)::foundation-model/(.+)", arn
            )
            profile = (
                f"arn:aws:bedrock:{self.region}:{self.account}:inference-profile/{self.model_id}"
            )
            if arn == profile and self.model_id.startswith("us."):
                continue
            if not foundation or foundation.group(2) != model_suffix:
                raise ValueError("Model grant must identify only the selected model/profile")
        if not self.model_id.startswith("us.") and self.model_resource_arns != (
            f"arn:aws:bedrock:{self.region}::foundation-model/{self.model_id}",
        ):
            raise ValueError("Regional model requires its exact regional resource")
        if self.model_id.startswith("us.") and (
            profile not in self.model_resource_arns
            or not any(":foundation-model/" in arn for arn in self.model_resource_arns)
        ):
            raise ValueError("Inference profile and its reviewed model destinations are required")

    @property
    def guardrail_arn(self) -> str:
        return f"arn:aws:bedrock:{self.region}:{self.account}:guardrail/{self.guardrail_id}"


def runtime_policy(settings: RuntimeSettings) -> dict:
    """The runtime can use its selected model, guardrail and read-only signal bucket."""
    log_prefix = (
        f"arn:aws:logs:{settings.region}:{settings.account}:log-group:"
        f"/aws/bedrock-agentcore/runtimes/{settings.runtime_name}-*"
    )
    policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Sid": "SelectedModel",
                "Effect": "Allow",
                "Action": ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"],
                "Resource": list(settings.model_resource_arns),
                "Condition": {
                    "StringEquals": {
                        "bedrock:GuardrailIdentifier": (
                            f"{settings.guardrail_arn}:{settings.guardrail_version}"
                        )
                    }
                },
            },
            {
                "Sid": "SelectedGuardrail",
                "Effect": "Allow",
                "Action": ["bedrock:ApplyGuardrail"],
                "Resource": settings.guardrail_arn,
            },
            {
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
            {
                "Sid": "LogDiscovery",
                "Effect": "Allow",
                "Action": ["logs:DescribeLogGroups"],
                "Resource": "*",
                "Condition": {"StringEquals": {"aws:RequestedRegion": settings.region}},
            },
            {
                "Sid": "RuntimeMetrics",
                "Effect": "Allow",
                "Action": ["cloudwatch:PutMetricData"],
                "Resource": "*",
                "Condition": {"StringEquals": {"cloudwatch:namespace": "bedrock-agentcore"}},
            },
            {
                "Sid": "ReadRuntimeArtifact",
                "Effect": "Allow",
                "Action": ["s3:GetObjectVersion"],
                "Resource": f"arn:aws:s3:::{settings.code_bucket}/{settings.code_key}",
                "Condition": {
                    "StringEquals": {
                        "s3:ResourceAccount": settings.account,
                        "s3:VersionId": settings.code_version,
                    }
                },
            },
            {
                "Sid": "ListSignalUploads",
                "Effect": "Allow",
                "Action": ["s3:ListBucket"],
                "Resource": f"arn:aws:s3:::{settings.signal_bucket}",
                "Condition": {"StringEquals": {"s3:ResourceAccount": settings.account}},
            },
            {
                "Sid": "ReadSignalUploads",
                "Effect": "Allow",
                "Action": ["s3:GetObject"],
                "Resource": f"arn:aws:s3:::{settings.signal_bucket}/*",
                "Condition": {"StringEquals": {"s3:ResourceAccount": settings.account}},
            },
            {
                "Sid": "NoAdministrationOrChaining",
                "Effect": "Deny",
                "Action": ["iam:*", "sts:*", "bedrock-agentcore:*"],
                "Resource": "*",
            },
        ],
    }

    if settings.code_kms_key_arn:
        context = f"arn:aws:s3:::{settings.code_bucket}"
        if not settings.code_bucket_key_enabled:
            context += f"/{settings.code_key}"
        policy["Statement"].append(
            {
                "Sid": "DecryptRuntimeArtifact",
                "Effect": "Allow",
                "Action": ["kms:Decrypt"],
                "Resource": settings.code_kms_key_arn,
                "Condition": {
                    "StringEquals": {
                        "kms:ViaService": f"s3.{settings.region}.amazonaws.com",
                        "kms:CallerAccount": settings.account,
                        "kms:EncryptionContext:aws:s3:arn": context,
                    }
                },
            }
        )
    if len(json.dumps(policy, separators=(",", ":"))) > 6144:
        raise ValueError("Runtime boundary exceeds IAM managed-policy size")
    return policy


def runtime_nag_exceptions(
    role: iam.Role, ceiling: iam.ManagedPolicy, settings: RuntimeSettings
) -> None:
    """Suppress only reviewed resource patterns on these two IAM resources."""
    log_prefix = (
        f"arn:aws:logs:{settings.region}:{settings.account}:log-group:"
        f"/aws/bedrock-agentcore/runtimes/{settings.runtime_name}-*"
    )
    if not isinstance(role.node.default_child, iam.CfnRole) or not isinstance(
        ceiling.node.default_child, iam.CfnManagedPolicy
    ):
        raise ValueError("Unreviewed runtime IAM construct shape")
    NagSuppressions.add_resource_suppressions(
        [role.node.default_child, ceiling.node.default_child],
        [
            {
                "id": "AwsSolutions-IAM5",
                "reason": "AgentCore generates this runtime's ID and log-stream suffixes. Only its exact account/region/name-prefixed log groups and streams receive create, stream-discovery and event-write permissions.",
                "appliesTo": [f"Resource::{log_prefix}", f"Resource::{log_prefix}:*"],
            },
            {
                "id": "AwsSolutions-IAM5",
                "reason": "DescribeLogGroups requires Resource:* and is restricted to the selected region. PutMetricData requires Resource:* and is restricted to namespace bedrock-agentcore. Regression contracts reject any other wildcard-resource Allow or weakened condition.",
                "appliesTo": ["Resource::*"],
            },
            {
                "id": "AwsSolutions-IAM5",
                "reason": "The S3 tools read uploaded objects only in the explicitly selected signal bucket. Object keys vary; only GetObject is allowed, with the selected account enforced through s3:ResourceAccount.",
                "appliesTo": [f"Resource::arn:aws:s3:::{settings.signal_bucket}/*"],
            },
        ],
    )


class AgentRuntimeStack(Stack):
    """A dedicated runtime and role, separate from restricted application bootstrap roles."""

    def __init__(self, scope: Construct, construct_id: str, settings: RuntimeSettings):
        super().__init__(
            scope,
            construct_id,
            env=Environment(account=settings.account, region=settings.region),
            synthesizer=CliCredentialsStackSynthesizer(),
        )
        policy = runtime_policy(settings)
        ceiling = iam.ManagedPolicy(
            self,
            "RuntimeBoundary",
            managed_policy_name=f"{settings.runtime_name}-boundary",
            path="/ambient-agent-runtime/",
            document=iam.PolicyDocument.from_json(policy),
        )
        role = iam.Role(
            self,
            "RuntimeRole",
            role_name=f"{settings.runtime_name}-execution",
            path="/ambient-agent-runtime/",
            assumed_by=iam.ServicePrincipal(
                "bedrock-agentcore.amazonaws.com",
                conditions={
                    "StringEquals": {"aws:SourceAccount": settings.account},
                    "ArnLike": {
                        "aws:SourceArn": (
                            f"arn:aws:bedrock-agentcore:{settings.region}:{settings.account}:"
                            f"runtime/{settings.runtime_name}-*"
                        )
                    },
                },
            ),
            permissions_boundary=ceiling,
            inline_policies={"RuntimeAccess": iam.PolicyDocument.from_json(policy)},
        )
        runtime_nag_exceptions(role, ceiling, settings)
        Aspects.of(self).add(AwsSolutionsChecks(verbose=True))
        runtime = agentcore.CfnRuntime(
            self,
            "Runtime",
            agent_runtime_name=settings.runtime_name,
            role_arn=role.role_arn,
            agent_runtime_artifact=agentcore.CfnRuntime.AgentRuntimeArtifactProperty(
                code_configuration=agentcore.CfnRuntime.CodeConfigurationProperty(
                    code=agentcore.CfnRuntime.CodeProperty(
                        s3=agentcore.CfnRuntime.S3LocationProperty(
                            bucket=settings.code_bucket,
                            prefix=settings.code_key,
                            version_id=settings.code_version,
                        )
                    ),
                    entry_point=["app.py"],
                    runtime="PYTHON_3_13",
                )
            ),
            network_configuration=agentcore.CfnRuntime.NetworkConfigurationProperty(
                network_mode="PUBLIC"
            ),
            protocol_configuration="HTTP",
            lifecycle_configuration=agentcore.CfnRuntime.LifecycleConfigurationProperty(
                idle_runtime_session_timeout=60, max_lifetime=300
            ),
            environment_variables={
                "AMBIENT_AGENT_CONFIG": "/var/task/agent/config.yaml",
                "AGENT_S3_BUCKET_NAME": settings.signal_bucket,
                "OTEL_SDK_DISABLED": "true",
            },
        )
        CfnOutput(self, "AgentRuntimeArn", value=runtime.ref)
        CfnOutput(self, "AgentRuntimeId", value=runtime.attr_agent_runtime_id)
        CfnOutput(self, "RuntimeRoleArn", value=role.role_arn)


def checked_metadata(metadata: object) -> list[tuple[str, dict]]:
    if not isinstance(metadata, dict) or any(
        not isinstance(entries, list)
        or any(
            not isinstance(entry, dict) or not isinstance(entry.get("type"), str)
            for entry in entries
        )
        for entries in metadata.values()
    ):
        raise ValueError("Malformed runtime synthesis metadata")
    return [(path, entry) for path, entries in metadata.items() for entry in entries]


def runtime_synthesis_metadata(output: Path, artifact_id: str) -> list[tuple[str, dict]]:
    """Read both public assembly metadata layouts without JSII interface conversion."""
    artifact = json.loads((output / "manifest.json").read_text())["artifacts"][artifact_id]
    if "metadata" not in artifact and "additionalMetadataFile" not in artifact:
        raise ValueError("Runtime synthesis metadata is missing")
    entries = checked_metadata(artifact["metadata"]) if "metadata" in artifact else []
    if "additionalMetadataFile" in artifact:
        name = artifact["additionalMetadataFile"]
        if (
            not isinstance(name, str)
            or not name
            or Path(name).is_absolute()
            or ".." in Path(name).parts
        ):
            raise ValueError("Invalid runtime synthesis metadata path")
        path = output.resolve()
        for part in Path(name).parts:
            path /= part
            if path.is_symlink():
                raise ValueError("Runtime synthesis metadata must not use symlinks")
        try:
            additional = json.loads(path.read_text())
        except (OSError, ValueError) as error:
            raise ValueError("Runtime synthesis metadata file is unreadable") from error
        entries.extend(checked_metadata(additional))
    return entries


def synthesize_runtime(settings: RuntimeSettings, output: Path) -> CloudAssembly:
    """Synthesize and reject unsuppressed compliance errors/warnings without deployment."""
    if output.exists():
        raise ValueError("Use a fresh assembly output directory")
    app = App(outdir=str(output))
    stack = AgentRuntimeStack(app, "ambient-agent-runtime", settings)
    assembly = app.synth()
    if any(
        entry.get("type") in ("aws:cdk:error", "aws:cdk:warning")
        for _, entry in runtime_synthesis_metadata(output, stack.artifact_id)
    ):
        raise ValueError("Runtime synthesis has unresolved compliance errors or warnings")
    return assembly


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--settings", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    values = json.loads(args.settings.read_text())
    values["model_resource_arns"] = tuple(values["model_resource_arns"])
    settings = RuntimeSettings(**values)
    synthesize_runtime(settings, args.output)


if __name__ == "__main__":
    main()
