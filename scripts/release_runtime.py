"""Version-pinned operational runtime artifacts and service readiness."""

import base64
import hashlib
import json
import tempfile
import time
from pathlib import Path

from scripts import release_changes as cf
from scripts.release_settings import (
    discover_encryption,
    runtime_output_arn,
    verify_object_encryption,
)

MMDS_CONFIGURATION = {"requireMMDSV2": True}


def verify_bucket_encryption(packet: dict, clients) -> None:
    observed = discover_encryption(packet["runtime"]["code_bucket"], packet["config"], clients)
    if observed != packet["runtime"]["code_encryption"]:
        raise ValueError("Bootstrap bucket encryption changed since preparation")


def upload_runtime(directory: Path, packet: dict, clients, journal: cf.Journal, report) -> dict:
    runtime = packet["runtime"]
    path = cf.safe_file(directory, runtime["package"])
    expected = runtime["zip_sha256"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError("Runtime ZIP changed before publishing")
    verify_bucket_encryption(packet, clients)
    s3 = clients("s3")
    target = {
        "Bucket": runtime["code_bucket"],
        "Key": runtime["code_key"],
        "ExpectedBucketOwner": packet["account"],
    }
    checksum = base64.b64encode(bytes.fromhex(expected)).decode()
    if (
        s3.get_bucket_versioning(
            Bucket=target["Bucket"], ExpectedBucketOwner=packet["account"]
        ).get("Status")
        != "Enabled"
    ):
        raise ValueError("Runtime artifacts require an enabled versioned bucket")
    retained = journal.entry("upload")
    validate_upload_journal(retained, target, checksum)
    version_args = {"VersionId": retained["version"]} if retained.get("version") else {}
    try:
        head = s3.head_object(**target, **version_args, ChecksumMode="ENABLED")
    except Exception as error:
        if not cf.missing(error):
            raise
        head = None
    if head is None:
        if retained.get("requested") or retained.get("version"):
            raise RuntimeError("Previous upload outcome is unknown; inspect before retry")
        report.checkpoint("upload_runtime_code")
        journal.record(
            "upload", requested=True, bucket=target["Bucket"], key=target["Key"], checksum=checksum
        )
        with path.open("rb") as stream:
            result = s3.put_object(
                **target,
                Body=stream,
                ContentLength=path.stat().st_size,
                IfNoneMatch="*",
                ChecksumSHA256=checksum,
                Metadata={"sha256": expected},
            )
        version = result.get("VersionId")
        if not version or version == "null":
            raise RuntimeError("Runtime artifact upload lacks an immutable version")
        journal.record("upload", version=version)
        version_args = {"VersionId": version}
        head = s3.head_object(**target, VersionId=version, ChecksumMode="ENABLED")
    if version_args and head.get("VersionId") != version_args["VersionId"]:
        raise ValueError("Runtime object version differs from the pinned version")
    if (
        head.get("ChecksumSHA256") != checksum
        or head.get("Metadata", {}).get("sha256") != expected
        or head.get("ContentLength") != path.stat().st_size
        or not head.get("VersionId")
        or head["VersionId"] == "null"
    ):
        raise ValueError("Existing runtime object does not match the reviewed bytes/version")
    verify_object_encryption(head, runtime["code_encryption"])
    journal.record("upload", verified=True, version=head["VersionId"])
    return {
        "code_bucket": target["Bucket"],
        "code_key": target["Key"],
        "code_version": head["VersionId"],
        "zip_sha256": expected,
    }


def runtime_template(directory: Path, packet: dict, uploaded: dict) -> str:
    from infrastructure.agent_runtime_stack import RuntimeSettings, synthesize_runtime

    settings = {
        **packet["runtime"]["settings"],
        **{k: uploaded[k] for k in ("code_bucket", "code_key", "code_version")},
    }
    settings["model_resource_arns"] = tuple(settings["model_resource_arns"])
    with tempfile.TemporaryDirectory(prefix="ambient-release-runtime-") as temporary:
        output = Path(temporary) / "assembly"
        synthesize_runtime(RuntimeSettings(**settings), output)
        body = json.loads((output / "ambient-agent-runtime.template.json").read_text())
    relative = "plans/ambient-agent-runtime.json"
    cf.write_new(cf.safe_file(directory, relative), body)
    return relative


def update_configuration(template: dict) -> dict:
    """Translate the reviewed CFN runtime into the exact post-create SDK update."""
    resources = [
        value
        for value in template.get("Resources", {}).values()
        if value.get("Type") == "AWS::BedrockAgentCore::Runtime"
    ]
    if len(resources) != 1:
        raise ValueError("Expected one reviewed runtime for MMDSv2 hardening")
    props = resources[0].get("Properties", {})
    expected = {
        "AgentRuntimeArtifact",
        "AgentRuntimeName",
        "EnvironmentVariables",
        "LifecycleConfiguration",
        "NetworkConfiguration",
        "PlatformVersion",
        "ProtocolConfiguration",
        "RoleArn",
    }
    if (
        set(props) != expected
        or props["NetworkConfiguration"] != {"NetworkMode": "PUBLIC"}
        or props["PlatformVersion"] != "V1"
    ):
        raise ValueError("Runtime hardening requires the exact reviewed serverless configuration")
    code = props["AgentRuntimeArtifact"]["CodeConfiguration"]
    source = code["Code"]["S3"]
    return {
        "agentRuntimeArtifact": {
            "codeConfiguration": {
                "code": {
                    "s3": {
                        "bucket": source["Bucket"],
                        "prefix": source["Prefix"],
                        "versionId": source["VersionId"],
                    }
                },
                "runtime": code["Runtime"],
                "entryPoint": code["EntryPoint"],
            }
        },
        "roleArn": props["RoleArn"],
        "environmentVariables": props["EnvironmentVariables"],
        "lifecycleConfiguration": {
            "idleRuntimeSessionTimeout": props["LifecycleConfiguration"][
                "IdleRuntimeSessionTimeout"
            ],
            "maxLifetime": props["LifecycleConfiguration"]["MaxLifetime"],
        },
        "networkConfiguration": {"networkMode": "PUBLIC"},
        "platformVersion": "V1",
        "protocolConfiguration": {"serverProtocol": props["ProtocolConfiguration"]},
        "metadataConfiguration": dict(MMDS_CONFIGURATION),
    }


def hardening_plan(template: dict, packet_sha: str) -> dict:
    configuration = update_configuration(template)
    return {
        "action": "bedrock-agentcore:UpdateAgentRuntime",
        "client_token": "release-mmdsv2-" + packet_sha[:32],
        "configuration": configuration,
        "configuration_sha256": cf.digest(configuration),
    }


def validate_hardening(template: dict, packet_sha: str, value: object) -> dict:
    expected = hardening_plan(template, packet_sha)
    if value != expected:
        raise ValueError("Runtime MMDSv2 hardening differs from the reviewed template")
    return expected


def _matches_configuration(live: dict, expected: dict, *, require_metadata: bool) -> bool:
    fields = {key: value for key, value in expected.items() if key != "metadataConfiguration"}
    return all(live.get(key) == value for key, value in fields.items()) and (
        not require_metadata
        or live.get("metadataConfiguration") == expected["metadataConfiguration"]
    )


def _ready(control, runtime_id: str, expected: dict, deadline: float) -> dict:
    while True:
        live = control.get_agent_runtime(agentRuntimeId=runtime_id)
        if not _matches_configuration(live, expected, require_metadata=True):
            if live.get("status") not in {"CREATING", "UPDATING"}:
                raise ValueError("Live runtime differs from the reviewed MMDSv2 configuration")
        elif live.get("status") == "READY":
            endpoint = control.get_agent_runtime_endpoint(
                agentRuntimeId=runtime_id, endpointName="DEFAULT"
            )
            version = live.get("agentRuntimeVersion")
            arn = live.get("agentRuntimeArn")
            if (
                isinstance(arn, str)
                and isinstance(version, str)
                and all(
                    endpoint.get(key) == value
                    for key, value in {
                        "agentRuntimeArn": arn,
                        "name": "DEFAULT",
                        "status": "READY",
                        "liveVersion": version,
                        "agentRuntimeEndpointArn": arn + "/runtime-endpoint/DEFAULT",
                    }.items()
                )
                and endpoint.get("targetVersion") in (None, version)
            ):
                return live
        if live.get("status") in {"CREATE_FAILED", "UPDATE_FAILED", "DELETE_FAILED"}:
            raise ValueError("Runtime MMDSv2 hardening reached a failed state")
        if time.monotonic() >= deadline:
            raise TimeoutError("Runtime MMDSv2 hardening did not become ready")
        time.sleep(5)


def harden_runtime(
    directory: Path,
    packet: dict,
    plan: dict,
    clients,
    journal: cf.Journal,
    report,
    deadline: float,
) -> None:
    """Apply the API-only MMDSv2 setting once, with durable intent and reconciliation."""
    entry = plan["change_sets"][0]
    template = json.loads(cf.safe_file(directory, entry["template"]).read_text())
    hardening = validate_hardening(template, plan["packet_sha256"], plan["runtime"]["hardening"])
    stack = cf.stack(clients("cloudformation"), entry["stack_id"])
    outputs = {value["OutputKey"]: value["OutputValue"] for value in stack.get("Outputs", [])}
    runtime_id = outputs.get("AgentRuntimeId")
    arn = runtime_output_arn(outputs, packet["account"], packet["region"])
    if (
        not isinstance(runtime_id, str)
        or arn
        != f"arn:aws:bedrock-agentcore:{packet['region']}:{packet['account']}:runtime/{runtime_id}"
    ):
        raise ValueError("Runtime hardening target identity differs")
    configuration = hardening["configuration"]
    request_hash = hardening["configuration_sha256"]
    operation = "harden:ambient-agent-runtime"
    retained = journal.entry(operation)
    binding = {
        "runtime_id": runtime_id,
        "client_token": hardening["client_token"],
        "configuration_sha256": request_hash,
    }
    if retained and any(retained.get(key) != value for key, value in binding.items()):
        raise ValueError("Runtime hardening journal binding changed")
    control = clients("bedrock-agentcore-control")
    live = control.get_agent_runtime(agentRuntimeId=runtime_id)
    if not _matches_configuration(live, configuration, require_metadata=False):
        raise ValueError("Runtime changed before MMDSv2 hardening")
    if live.get("metadataConfiguration") == MMDS_CONFIGURATION:
        _ready(control, runtime_id, configuration, deadline)
        journal.record(operation, **binding, requested=True, completed=True)
        return
    if retained.get("requested"):
        if live.get("status") == "UPDATING":
            _ready(control, runtime_id, configuration, deadline)
            journal.record(operation, completed=True)
            return
        raise RuntimeError("Previous runtime hardening outcome is unknown; no blind retry")
    if live.get("status") != "READY":
        raise ValueError("Runtime must be ready before MMDSv2 hardening")
    journal.record(operation, **binding, requested=True)
    report.checkpoint("harden_runtime")
    control.update_agent_runtime(
        agentRuntimeId=runtime_id,
        clientToken=hardening["client_token"],
        **configuration,
    )
    _ready(control, runtime_id, configuration, deadline)
    journal.record(operation, completed=True)


def verify_runtime(clients, packet: dict, plan: dict, stack_info: dict) -> dict:
    outputs = {v["OutputKey"]: v["OutputValue"] for v in stack_info.get("Outputs", [])}
    runtime_id = outputs["AgentRuntimeId"]
    runtime = clients("bedrock-agentcore-control").get_agent_runtime(agentRuntimeId=runtime_id)
    endpoint = clients("bedrock-agentcore-control").get_agent_runtime_endpoint(
        agentRuntimeId=runtime_id, endpointName="DEFAULT"
    )
    if (
        runtime["agentRuntimeArn"]
        != runtime_output_arn(outputs, packet["account"], packet["region"])
        or runtime["roleArn"] != outputs["RuntimeRoleArn"]
    ):
        raise ValueError("Runtime output identity differs from the deployed service")
    if (
        runtime["status"] != "READY"
        or runtime.get("metadataConfiguration") != MMDS_CONFIGURATION
        or runtime.get("platformVersion") != "V1"
        or endpoint["status"] != "READY"
        or endpoint["agentRuntimeArn"] != runtime["agentRuntimeArn"]
    ):
        raise ValueError("Runtime or DEFAULT endpoint is not ready")
    if endpoint.get("liveVersion") != runtime["agentRuntimeVersion"] or endpoint.get(
        "targetVersion"
    ) not in (None, runtime["agentRuntimeVersion"]):
        raise ValueError("DEFAULT endpoint does not target the reviewed live version")
    artifact = runtime["agentRuntimeArtifact"]["codeConfiguration"]
    if artifact != {
        "code": {
            "s3": {
                "bucket": plan["runtime"]["code_bucket"],
                "prefix": plan["runtime"]["code_key"],
                "versionId": plan["runtime"]["code_version"],
            }
        },
        "entryPoint": ["app.py"],
        "runtime": "PYTHON_3_13",
    }:
        raise ValueError("Live runtime code differs from the reviewed version")
    if runtime["agentRuntimeName"] != packet["config"]["runtime_name"]:
        raise ValueError("Unexpected runtime name")
    return {
        "runtime_arn": runtime["agentRuntimeArn"],
        "runtime_version": runtime["agentRuntimeVersion"],
        "default_ready": True,
    }


def validate_upload_journal(retained, target, checksum) -> None:
    for key, value in {
        "bucket": target["Bucket"],
        "key": target["Key"],
        "checksum": checksum,
    }.items():
        if key in retained and retained[key] != value:
            raise ValueError("Upload journal identity changed")
