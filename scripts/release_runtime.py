"""Version-pinned operational runtime artifacts and service readiness."""

import base64
import hashlib
import json
import tempfile
from pathlib import Path

from scripts import release_changes as cf
from scripts.release_settings import discover_encryption, verify_object_encryption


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


def verify_runtime(clients, packet: dict, plan: dict, stack_info: dict) -> dict:
    outputs = {v["OutputKey"]: v["OutputValue"] for v in stack_info.get("Outputs", [])}
    runtime_id = outputs["AgentRuntimeId"]
    runtime = clients("bedrock-agentcore-control").get_agent_runtime(agentRuntimeId=runtime_id)
    endpoint = clients("bedrock-agentcore-control").get_agent_runtime_endpoint(
        agentRuntimeId=runtime_id, endpointName="DEFAULT"
    )
    if (
        runtime["agentRuntimeArn"] != outputs["AgentRuntimeArn"]
        or runtime["roleArn"] != outputs["RuntimeRoleArn"]
    ):
        raise ValueError("Runtime output identity differs from the deployed service")
    if (
        runtime["status"] != "READY"
        or endpoint["status"] != "READY"
        or endpoint["agentRuntimeArn"] != runtime["agentRuntimeArn"]
    ):
        raise ValueError("Runtime or DEFAULT endpoint is not ready")
    if (
        endpoint.get("liveVersion") != runtime["agentRuntimeVersion"]
        or endpoint.get("targetVersion") != runtime["agentRuntimeVersion"]
    ):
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
