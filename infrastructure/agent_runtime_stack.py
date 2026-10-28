"""Explicit-input AgentCore CodeZip stack; synthesis never publishes or invokes."""

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path

from aws_cdk import App, Aspects, CfnOutput, CliCredentialsStackSynthesizer, Environment, Stack
from aws_cdk import aws_bedrockagentcore as agentcore
from aws_cdk.cx_api import CloudAssembly
from cdk_nag import AwsSolutionsChecks
from constructs import Construct

from infrastructure.runtime_access import runtime_role_arn, validate_config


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
        validate_config(
            {
                "account": self.account,
                "region": self.region,
                "runtime_name": self.runtime_name,
                "bucket": self.code_bucket,
                "signal_bucket": self.signal_bucket,
                "model_id": self.model_id,
                "guardrail_id": self.guardrail_id,
                "guardrail_version": self.guardrail_version,
                "code_kms_key_arn": self.code_kms_key_arn,
                "code_bucket_key_enabled": self.code_bucket_key_enabled,
            }
        )
        if not re.fullmatch(r"operational-runtime/[0-9a-f]{64}\.zip", self.code_key):
            raise ValueError("Content-addressed operational runtime ZIP required")
        if (
            not re.fullmatch(r"[A-Za-z0-9._~+/=-]{1,1024}", self.code_version)
            or self.code_version == "null"
        ):
            raise ValueError("A versioned source object is required")
        if self.model_resource_arns != (
            f"arn:aws:bedrock:{self.region}::foundation-model/{self.model_id}",
        ):
            raise ValueError("Selected model resource must match the administrator ceiling")

    @property
    def guardrail_arn(self) -> str:
        return f"arn:aws:bedrock:{self.region}:{self.account}:guardrail/{self.guardrail_id}"


class AgentRuntimeStack(Stack):
    """A runtime using an immutable external administrator-owned execution role."""

    def __init__(self, scope: Construct, construct_id: str, settings: RuntimeSettings):
        super().__init__(
            scope,
            construct_id,
            env=Environment(account=settings.account, region=settings.region),
            synthesizer=CliCredentialsStackSynthesizer(),
        )
        Aspects.of(self).add(AwsSolutionsChecks(verbose=True))
        runtime = agentcore.CfnRuntime(
            self,
            "Runtime",
            agent_runtime_name=settings.runtime_name,
            role_arn=runtime_role_arn(settings.account, settings.runtime_name),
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
            platform_version="V1",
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
        CfnOutput(
            self, "RuntimeRoleArn", value=runtime_role_arn(settings.account, settings.runtime_name)
        )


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
