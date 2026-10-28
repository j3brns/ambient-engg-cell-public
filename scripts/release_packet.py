"""Immutable, source-bound operational release packets; verification never calls AWS."""

import hashlib
import json
import re
import subprocess
import zipfile
from pathlib import Path, PurePosixPath

from infrastructure.agent_access import validate_agent_access
from scripts.release_settings import (
    ADMIN_STACK,
    admin_review,
    authority_binding,
    check_admin_snapshot,
    check_resource_identities,
    check_runtime_ownership,
    runtime_settings,
)
from scripts.review_agent_features import verify_operational

ROOT = Path(__file__).resolve().parents[1]
STACKS = ("CDKToolkit", "amb-sandbox", "amb-sandbox-MultiAgent")
RUNTIME_STACK = "ambient-agent-runtime"
CONFIG_KEYS = {
    "account",
    "region",
    "runtime_name",
    "model_id",
    "guardrail_id",
    "guardrail_version",
    "application_boundary_arn",
    "deploy_role_arn",
    "execution_role_arn",
    "application_config",
}
APP_KEYS = {
    "stack_name",
    "monitoring",
    "cognito",
    "retain_data_on_delete",
    "enable_api_tracing",
    "enable_waf",
    "cloudfront_cache_disable",
    "allowed_agent_regions",
    "ip_allow_list",
}
PACKET_KEYS = {
    "schema",
    "authority",
    "stage",
    "source_revision",
    "account",
    "region",
    "config",
    "snapshots",
    "runtime",
    "templates",
    "files",
    "expected_side_effects",
    "runtime_identity_service_role_present",
}


SIDE_EFFECTS = [
    "DEFAULT runtime endpoint",
    "Runtime workload identity",
    "Service-created runtime log group",
    "MMDSv2 hardening update",
]


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def unlinked(path: Path) -> None:
    absolute = path.absolute()
    if any(part.is_symlink() for part in (absolute, *absolute.parents)):
        raise ValueError("Release paths must not contain symlinks")


def artifact(directory: Path, relative: str) -> Path:
    if (
        not isinstance(relative, str)
        or "\\" in relative
        or PurePosixPath(relative).is_absolute()
        or any(part in ("", ".", "..") for part in relative.split("/"))
        or not relative.startswith("inputs/")
    ):
        raise ValueError("Packet artifacts must stay inside inputs")
    path = directory / relative
    unlinked(path)
    if not path.is_file():
        raise ValueError("Packet artifact is missing")
    return path


def inventory(directory: Path) -> dict[str, str]:
    unlinked(directory)
    inputs = directory / "inputs"
    unlinked(inputs)
    if not inputs.is_dir():
        raise ValueError("Packet inputs are missing")
    files = {}
    for path in sorted(inputs.rglob("*")):
        unlinked(path)
        if path.is_file():
            files[path.relative_to(directory).as_posix()] = digest(path)
    if not files:
        raise ValueError("Empty packet inputs")
    return files


def checked_email(value: object) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value))


def validate_config(config: dict) -> dict:
    if not isinstance(config, dict) or set(config) != CONFIG_KEYS:
        raise ValueError("Unexpected or missing release configuration fields")
    config = json.loads(json.dumps(config))
    account = config["account"]
    if not isinstance(account, str) or not re.fullmatch(r"[0-9]{12}", account):
        raise ValueError("Explicit account required")
    if config["region"] != "us-east-1" or config["model_id"] != "amazon.nova-lite-v1:0":
        raise ValueError("Only the reviewed regional Nova Lite profile is supported")
    if not isinstance(config["runtime_name"], str) or not re.fullmatch(
        r"[A-Za-z][A-Za-z0-9_]{0,47}", config["runtime_name"]
    ):
        raise ValueError("Invalid runtime name")
    for key, pattern in (
        ("guardrail_id", r"[a-z0-9]{1,64}"),
        ("guardrail_version", r"[1-9][0-9]*"),
        ("application_boundary_arn", rf"arn:aws:iam::{account}:policy/[A-Za-z0-9_+=,.@/-]+"),
        ("deploy_role_arn", rf"arn:aws:iam::{account}:role/[A-Za-z0-9_+=,.@/-]+"),
        ("execution_role_arn", rf"arn:aws:iam::{account}:role/[A-Za-z0-9_+=,.@/-]+"),
    ):
        if not isinstance(config[key], str) or not re.fullmatch(pattern, config[key]):
            raise ValueError("Invalid exact release identity")
    validate_application_config(config["application_config"])
    return config


def validate_application_config(app: dict) -> None:
    if (
        not isinstance(app, dict)
        or set(app) - APP_KEYS
        or not {"stack_name", "monitoring", "cognito"} <= set(app)
    ):
        raise ValueError("Unexpected or missing application configuration fields")
    if app["stack_name"] != "amb-sandbox":
        raise ValueError("Only the existing sandbox application is supported")
    monitoring, cognito = app["monitoring"], app["cognito"]
    if not isinstance(monitoring, dict) or set(monitoring) != {
        "alert_email",
        "enable_cloudwatch_alerts",
    }:
        raise ValueError("Explicit monitoring configuration required")
    if (
        not checked_email(monitoring["alert_email"])
        or type(monitoring["enable_cloudwatch_alerts"]) is not bool
    ):
        raise ValueError("Invalid monitoring configuration")
    if (
        not isinstance(cognito, dict)
        or set(cognito) != {"users"}
        or not isinstance(cognito["users"], list)
        or not cognito["users"]
        or not all(checked_email(v) for v in cognito["users"])
    ):
        raise ValueError("Explicit Cognito users required")
    for name in (
        "retain_data_on_delete",
        "enable_api_tracing",
        "enable_waf",
        "cloudfront_cache_disable",
    ):
        if name in app and type(app[name]) is not bool:
            raise ValueError("Application controls must be booleans")
    if app.get("enable_api_tracing", False) or app.get("enable_waf", False):
        raise ValueError("Tracing and WAF remain outside this activation")
    if app.get("allowed_agent_regions", []) != [] or app.get("ip_allow_list") not in (None, []):
        raise ValueError("Additional regions and network policy changes require separate review")


def require_source(revision: str) -> None:
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Exact source revision required")
    actual = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, timeout=30
    ).strip()
    dirty = subprocess.check_output(
        ["git", "status", "--porcelain", "--untracked-files=all"], cwd=ROOT, text=True, timeout=30
    )
    if actual != revision or dirty:
        raise ValueError("Prepare requires a clean exact source checkout")


def prepare(directory: Path, revision: str, config: dict, stage: str, clients, report) -> dict:
    from scripts import release_prepare

    config = validate_config(config)
    if stage not in {"runtime", "application"}:
        raise ValueError("Unknown release stage")
    require_source(revision)
    unlinked(directory)
    if directory.exists():
        raise ValueError("Use a fresh packet directory")
    directory.mkdir(parents=True)
    (directory / "inputs").mkdir()
    packet = {
        "schema": 3,
        "authority": authority_binding(),
        "stage": stage,
        "source_revision": revision,
        "account": config["account"],
        "region": config["region"],
        "config": config,
    }
    report.checkpoint("snapshot_existing_stacks")
    packet["snapshots"] = release_prepare.snapshots(directory, config, stage, clients)
    packet["expected_side_effects"] = SIDE_EFFECTS
    packet["runtime_identity_service_role_present"] = release_prepare.identity_service_role(clients)
    report.checkpoint("build_runtime_package")
    packet["runtime"] = release_prepare.prepare_runtime_package(
        directory, revision, config, packet["snapshots"], clients
    )
    packet["templates"] = {}
    if stage == "application":
        report.checkpoint("prepare_operational_assembly")
        release_prepare.application(directory, revision, config, packet, clients)
    packet["files"] = inventory(directory)
    (directory / "packet.json").write_bytes(canonical(packet))
    verify_packet(directory, revision, digest(directory / "packet.json"), stage)
    return packet


def check_snapshot(directory: Path, name: str, snapshot: dict, account: str) -> None:
    from scripts.release_live import validate_authorization

    if name not in {*STACKS, ADMIN_STACK, RUNTIME_STACK} or not isinstance(snapshot, dict):
        raise ValueError("Unexpected snapshot")
    expected = {
        "stack_id",
        "template",
        "parameters",
        "role_arn",
        "resources",
        "role_ids",
        "outputs",
        "authorization",
    }
    if set(snapshot) != expected or not re.fullmatch(
        rf"arn:aws:cloudformation:us-east-1:{account}:stack/{re.escape(name)}/[A-Za-z0-9-]+",
        snapshot.get("stack_id", ""),
    ):
        raise ValueError("Snapshot stack identity is invalid")
    artifact(directory, snapshot["template"])
    validate_authorization(
        json.loads(artifact(directory, snapshot["authorization"]).read_text()), account
    )
    if snapshot["role_arn"] is not None and not re.fullmatch(
        rf"arn:aws:iam::{account}:role/[A-Za-z0-9_+=,.@/-]+", snapshot["role_arn"]
    ):
        raise ValueError("Snapshot execution role target mismatch")
    check_resource_identities(snapshot)
    if not isinstance(snapshot["parameters"], list) or any(
        not isinstance(p, dict)
        or not {"ParameterKey", "ParameterValue"} <= set(p)
        or set(p) - {"ParameterKey", "ParameterValue", "ResolvedValue"}
        or not all(isinstance(v, str) for v in p.values())
        for p in snapshot["parameters"]
    ):
        raise ValueError("Snapshot parameters are invalid")
    if len({p["ParameterKey"] for p in snapshot["parameters"]}) != len(snapshot["parameters"]):
        raise ValueError("Duplicate snapshot parameters")
    for arn, role_id in snapshot["role_ids"].items():
        if not re.fullmatch(
            rf"arn:aws:iam::{account}:role/[A-Za-z0-9_+=,.@/-]+", arn
        ) or not re.fullmatch(r"AROA[A-Z0-9]+", role_id):
            raise ValueError("Snapshot role identity is invalid")


def check_runtime_package(directory: Path, packet: dict) -> None:
    runtime, config = packet["runtime"], packet["config"]
    keys = {
        "package",
        "review",
        "zip_sha256",
        "code_bucket",
        "code_encryption",
        "code_key",
        "signal_bucket",
        "settings",
    }
    if packet["stage"] == "application":
        keys |= {
            "arn",
            "runtime_id",
            "runtime_stack_id",
            "callers",
            "caller_role_ids",
            "observed",
            "code_version",
            "code_checksum_sha256",
        }
    if not isinstance(runtime, dict) or set(runtime) != keys:
        raise ValueError("Unexpected runtime packet fields")
    if (
        runtime["package"] != "inputs/runtime-package/runtime.zip"
        or runtime["review"] != "inputs/runtime-package/review.json"
    ):
        raise ValueError("Unexpected runtime package location")
    expected_bucket = [
        v["physical_id"]
        for v in packet["snapshots"]["CDKToolkit"]["resources"]
        if v["logical_id"] == "StagingBucket" and v["type"] == "AWS::S3::Bucket"
    ]
    if expected_bucket != [runtime["code_bucket"]] or runtime["signal_bucket"] != packet[
        "snapshots"
    ]["amb-sandbox-MultiAgent"]["outputs"].get("SignalUploadsBucketName"):
        raise ValueError("Runtime artifact or signal bucket differs from the existing stack")
    if not any(
        r["type"] == "AWS::S3::Bucket" and r["physical_id"] == runtime["signal_bucket"]
        for r in packet["snapshots"]["amb-sandbox-MultiAgent"]["resources"]
    ):
        raise ValueError("Runtime signal bucket is not owned by the existing platform stack")
    archive = artifact(directory, runtime["package"])
    review = json.loads(artifact(directory, runtime["review"]).read_text())
    if digest(archive) != runtime["zip_sha256"] or review["zip_sha256"] != runtime["zip_sha256"]:
        raise ValueError("Runtime package hash mismatch")
    if runtime["code_key"] != f"operational-runtime/{runtime['zip_sha256']}.zip":
        raise ValueError("Runtime source key must be content addressed")
    expected = {
        "source_revision": packet["source_revision"],
        "runtime": "PYTHON_3_13",
        "architecture": "arm64",
        "model_id": config["model_id"],
        "guardrail_arn": f"arn:aws:bedrock:us-east-1:{config['account']}:guardrail/{config['guardrail_id']}",
        "guardrail_version": config["guardrail_version"],
        "max_output_tokens": 512,
        "max_iterations": 3,
        "tools": ["human_input", "s3_list", "s3_reader", "text_inspection"],
        "uploaded": False,
    }
    if any(review.get(k) != v for k, v in expected.items()):
        raise ValueError("Runtime package/config/source mismatch")
    verify_zip(archive, review)
    if runtime["settings"] != runtime_settings(config, runtime):
        raise ValueError("Runtime settings mismatch")


def verify_zip(path: Path, review: dict) -> None:
    found = {}
    with zipfile.ZipFile(path) as archive:
        entries = archive.infolist()
        if (
            len({v.filename for v in entries}) != len(entries)
            or sum(v.file_size for v in entries) > 750 * 1024 * 1024
        ):
            raise ValueError("Duplicate or oversized runtime ZIP")
        for entry in entries:
            name = PurePosixPath(entry.filename)
            if (
                name.is_absolute()
                or ".." in name.parts
                or "\\" in entry.filename
                or (entry.external_attr >> 16) & 0o170000 == 0o120000
            ):
                raise ValueError("Runtime ZIP path or symlink is unsafe")
            if entry.is_dir():
                continue
            value = hashlib.sha256()
            with archive.open(entry) as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    value.update(block)
            found[entry.filename] = value.hexdigest()
    if found != review.get("files") or "app.py" not in found or "agent/config.yaml" not in found:
        raise ValueError("Runtime ZIP inventory mismatch")


def verify_packet(directory: Path, revision: str, approved: str, stage: str) -> dict:
    unlinked(directory / "packet.json")
    if not re.fullmatch(r"[0-9a-f]{64}", approved) or digest(directory / "packet.json") != approved:
        raise ValueError("Packet approval digest mismatch")
    packet = json.loads((directory / "packet.json").read_text())
    if (
        not isinstance(packet, dict)
        or set(packet) != PACKET_KEYS
        or packet["schema"] != 3
        or type(packet["schema"]) is not int
    ):
        raise ValueError("Unexpected packet schema")
    if (
        stage not in {"runtime", "application"}
        or packet["stage"] != stage
        or packet["source_revision"] != revision
        or not re.fullmatch(r"[0-9a-f]{40}", revision)
    ):
        raise ValueError("Packet source or stage mismatch")
    if packet["authority"] != authority_binding():
        raise ValueError("Packet authority differs from the source-bound local SSO identity")
    config = validate_config(packet["config"])
    if (
        packet["expected_side_effects"] != SIDE_EFFECTS
        or packet["runtime_identity_service_role_present"] is not True
    ):
        raise ValueError("Unreviewed runtime service side effects")
    if (packet["account"], packet["region"]) != (config["account"], config["region"]):
        raise ValueError("Packet target mismatch")
    if inventory(directory) != packet["files"]:
        raise ValueError("Packet inputs changed")
    check_snapshots(directory, packet)
    check_runtime_package(directory, packet)
    check_admin_snapshot(directory, packet)
    if stage == "application":
        check_application(directory, packet)
    elif packet["templates"]:
        raise ValueError("Runtime template must wait for the versioned upload")
    return packet


def check_snapshots(directory: Path, packet: dict) -> None:
    snapshots = packet["snapshots"]
    if not {*STACKS, ADMIN_STACK} <= set(snapshots) or set(snapshots) - {
        *STACKS,
        ADMIN_STACK,
        RUNTIME_STACK,
    }:
        raise ValueError("Missing or unexpected stack snapshots")
    for name, snapshot in snapshots.items():
        check_snapshot(directory, name, snapshot, packet["account"])
        if name == RUNTIME_STACK:
            check_runtime_ownership(
                json.loads(artifact(directory, snapshot["template"]).read_text()),
                snapshot["resources"],
                packet["config"],
            )


def check_application(directory: Path, packet: dict) -> None:
    config, runtime, snapshots = packet["config"], packet["runtime"], packet["snapshots"]
    if RUNTIME_STACK not in snapshots or set(packet["templates"]) != set(STACKS):
        raise ValueError(
            "Application release requires the existing runtime and all template bindings"
        )
    validate_agent_access(
        config["account"], config["application_boundary_arn"], runtime["arn"], runtime["callers"]
    )
    if set(runtime["caller_role_ids"]) != set(runtime["callers"]) or any(
        snapshots["amb-sandbox-MultiAgent"]["role_ids"].get(arn) != runtime["caller_role_ids"][kind]
        for kind, arn in runtime["callers"].items()
    ):
        raise ValueError("Caller role identity mismatch")
    assembly = artifact(directory, packet["templates"]["amb-sandbox-MultiAgent"]).parent
    review = assembly / "review.json"
    verify_operational(
        assembly,
        packet["source_revision"],
        config["account"],
        config["application_boundary_arn"],
        runtime["arn"],
        runtime["callers"],
        {
            "assumeRoleArn": config["deploy_role_arn"],
            "cloudFormationExecutionRoleArn": config["execution_role_arn"],
        },
        digest(review),
    )
    base = json.loads(artifact(directory, packet["templates"]["amb-sandbox"]).read_text())
    if base != json.loads(artifact(directory, snapshots["amb-sandbox"]["template"]).read_text()):
        raise ValueError("Base stack changes are forbidden")
    from infrastructure.agent_access import build_platform_policies

    old = json.loads(artifact(directory, snapshots["CDKToolkit"]["template"]).read_text())
    desired = json.loads(artifact(directory, packet["templates"]["CDKToolkit"]).read_text())
    expected = json.loads(json.dumps(old))
    expected["Resources"]["SandboxApplicationBoundary"]["Properties"]["PolicyDocument"] = (
        build_platform_policies(
            config["account"],
            config["application_boundary_arn"],
            runtime["arn"],
            runtime["callers"],
        )["application_boundary"]
    )
    if json.loads(artifact(directory, "inputs/admin-review.json").read_text()) != admin_review(
        packet, old, desired
    ):
        raise ValueError("Admin boundary review does not match the sealed proposal")
    if desired != expected:
        raise ValueError("Bootstrap changes exceed the selected boundary update")
