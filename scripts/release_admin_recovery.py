"""Delete only an approved, empty failed runtime stack; preserve its reviewed asset."""

import base64
import hashlib
import json
import re
import time
from pathlib import Path

from scripts import release_changes as cf
from scripts.release_packet import inventory, require_source
from scripts.release_settings import verify_object_encryption

STACK_NAME = "ambient-agent-runtime"
RUNTIME_NAME = "ambient_cell_agent"
LOG_PREFIX = "/aws/bedrock-agentcore/runtimes/ambient_cell_agent"


def _read(directory: Path, name: str) -> tuple[dict, bytes]:
    path = cf.safe_file(directory, name)
    raw = path.read_bytes()
    if len(raw) > 16_000_000:
        raise ValueError("Recovery input exceeds size limit")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("Recovery input must be an object")
    return value, raw


def approved_failure(directory: Path, packet_sha: str, plan_sha: str) -> tuple[dict, dict]:
    """Validate the historical failed packet and exact executed plan without old source."""
    if not re.fullmatch(r"[0-9a-f]{64}", packet_sha) or not re.fullmatch(r"[0-9a-f]{64}", plan_sha):
        raise ValueError("Exact failed packet and plan approvals required")
    packet, packet_raw = _read(directory, "packet.json")
    plan, plan_raw = _read(directory, "plan.json")
    if hashlib.sha256(packet_raw).hexdigest() != packet_sha:
        raise ValueError("Failed runtime packet approval mismatch")
    if hashlib.sha256(plan_raw).hexdigest() != plan_sha:
        raise ValueError("Failed runtime plan approval mismatch")
    if packet.get("files") != inventory(directory):
        raise ValueError("Failed runtime packet inputs changed")
    if (
        packet.get("schema") != 3
        or packet.get("stage") != "runtime"
        or packet.get("account") != "619827396949"
        or packet.get("region") != "us-east-1"
        or packet.get("authority", {}).get("authority_mode") != "local-sso"
        or not re.fullmatch(r"[0-9a-f]{40}", packet.get("source_revision", ""))
    ):
        raise ValueError("Failed runtime packet identity changed")
    entries = plan.get("change_sets")
    if (
        plan.get("schema") != 2
        or plan.get("stage") != "runtime"
        or plan.get("source_revision") != packet["source_revision"]
        or plan.get("account") != packet["account"]
        or plan.get("region") != packet["region"]
        or plan.get("authority") != packet["authority"]
        or plan.get("packet_sha256") != packet_sha
        or not isinstance(entries, list)
        or len(entries) != 1
    ):
        raise ValueError("Failed runtime plan identity changed")
    cf.verify_plan_files(directory, plan)
    entry = entries[0]
    changes = entry.get("changes")
    change = changes[0].get("ResourceChange", {}) if isinstance(changes, list) and changes else {}
    if (
        entry.get("stack_name") != STACK_NAME
        or entry.get("change_type") != "CREATE"
        or entry.get("parameters") != []
        or entry.get("role_arn") is not None
        or not re.fullmatch(
            rf"arn:aws:cloudformation:us-east-1:{packet['account']}:stack/{STACK_NAME}/[a-zA-Z0-9-]+",
            entry.get("stack_id", ""),
        )
        or not re.fullmatch(
            rf"arn:aws:cloudformation:us-east-1:{packet['account']}:changeSet/[a-zA-Z0-9-]+/[a-zA-Z0-9-]+",
            entry.get("change_set_id", ""),
        )
        or not isinstance(changes, list)
        or len(changes) != 1
        or change.get("Action") != "Add"
        or change.get("LogicalResourceId") != "Runtime"
        or change.get("ResourceType") != "AWS::BedrockAgentCore::Runtime"
    ):
        raise ValueError("Failed runtime plan scope changed")
    runtime = plan.get("runtime", {})
    prepared = packet.get("runtime", {})
    if (
        runtime.get("code_bucket") != prepared.get("code_bucket")
        or runtime.get("code_key") != prepared.get("code_key")
        or runtime.get("zip_sha256") != prepared.get("zip_sha256")
        or not isinstance(runtime.get("code_version"), str)
        or not runtime["code_version"]
    ):
        raise ValueError("Failed runtime asset identity changed")
    return packet, plan


def _items(client, operation: str, key: str, **arguments):
    token = None
    seen = set()
    for _ in range(100):
        request = dict(arguments)
        if token:
            request["nextToken"] = token
        page = getattr(client, operation)(**request)
        yield from page.get(key, [])
        token = page.get("nextToken")
        if not token:
            return
        if token in seen:
            raise ValueError("Recovery pagination did not advance")
        seen.add(token)
    raise ValueError("Recovery pagination exceeded its bound")


def verify_service_residuals(clients) -> None:
    runtimes = _items(clients("bedrock-agentcore-control"), "list_agent_runtimes", "agentRuntimes")
    if any(value.get("agentRuntimeName", "").startswith(RUNTIME_NAME) for value in runtimes):
        raise ValueError("AgentCore runtime residual remains")
    identities = _items(
        clients("bedrock-agentcore-control"),
        "list_workload_identities",
        "workloadIdentities",
    )
    if any(value.get("name", "").startswith(RUNTIME_NAME) for value in identities):
        raise ValueError("Runtime workload identity residual remains")
    groups = _items(
        clients("logs"),
        "describe_log_groups",
        "logGroups",
        logGroupNamePrefix=LOG_PREFIX,
    )
    if any(value.get("logGroupName", "").startswith(LOG_PREFIX) for value in groups):
        raise ValueError("Runtime log residual remains")


def verify_residuals(directory: Path, plan: dict, clients) -> None:
    entry = plan["change_sets"][0]
    cfn = clients("cloudformation")
    current = cf.stack(cfn, entry["stack_id"])
    if current is None or current["StackId"] != entry["stack_id"]:
        raise ValueError("Failed runtime stack identity changed")
    if current["StackStatus"] not in {"ROLLBACK_COMPLETE", "DELETE_IN_PROGRESS"}:
        raise ValueError("Runtime stack is not an approved failed cleanup target")
    expected = json.loads(cf.safe_file(directory, entry["template"]).read_text())
    if (
        current.get("RoleARN") is not None
        or cf.parameters(current.get("Parameters", []))
        or cf.template(cfn, entry["stack_id"]) != expected
    ):
        raise ValueError("Failed runtime stack configuration changed")
    resources = [
        resource
        for page in cf.pages(cfn, "list_stack_resources", StackName=entry["stack_id"])
        for resource in page["StackResourceSummaries"]
    ]
    if len(resources) != 1:
        raise ValueError("Failed runtime stack has unexpected resources")
    resource = resources[0]
    if (
        resource.get("LogicalResourceId") != "Runtime"
        or resource.get("ResourceType") != "AWS::BedrockAgentCore::Runtime"
        or resource.get("ResourceStatus") != "DELETE_COMPLETE"
        or resource.get("PhysicalResourceId") not in (None, "")
    ):
        raise ValueError("Failed runtime resource was not fully removed")
    verify_service_residuals(clients)


def verify_asset(directory: Path, packet: dict, plan: dict, clients) -> None:
    runtime = plan["runtime"]
    expected = runtime["zip_sha256"]
    package = cf.safe_file(directory, packet["runtime"]["package"])
    if hashlib.sha256(package.read_bytes()).hexdigest() != expected:
        raise ValueError("Preserved runtime asset changed locally")
    head = clients("s3").head_object(
        Bucket=runtime["code_bucket"],
        Key=runtime["code_key"],
        VersionId=runtime["code_version"],
        ChecksumMode="ENABLED",
        ExpectedBucketOwner=packet["account"],
    )
    checksum = base64.b64encode(bytes.fromhex(expected)).decode()
    if (
        head.get("VersionId") != runtime["code_version"]
        or head.get("ChecksumSHA256") != checksum
        or head.get("ContentLength") != package.stat().st_size
    ):
        raise ValueError("Preserved runtime asset identity changed")
    verify_object_encryption(head, packet["runtime"]["code_encryption"])


def _wait_deleted(cfn, stack_id: str, report, deadline: float) -> None:
    while time.monotonic() < deadline:
        current = cf.stack(cfn, stack_id)
        report.observe(stack=current)
        if current is None or current.get("StackStatus") == "DELETE_COMPLETE":
            return
        if current.get("StackStatus") != "DELETE_IN_PROGRESS":
            raise RuntimeError("Failed runtime cleanup entered an unexpected state")
        time.sleep(5)
    raise TimeoutError("Failed runtime cleanup did not complete")


def cleanup(directory: Path, packet: dict, plan: dict, clients, report) -> None:
    entry = plan["change_sets"][0]
    journal = cf.Journal(directory, plan["packet_sha256"])
    operation = "cleanup:ambient-agent-runtime"
    token = (
        "ambient-runtime-cleanup-"
        + hashlib.sha256((entry["stack_id"] + cf.digest(plan)).encode()).hexdigest()[:40]
    )
    retained = journal.entry(operation)
    binding = {"stack_id": entry["stack_id"], "client_token": token}
    if retained and any(retained.get(key) != value for key, value in binding.items()):
        raise ValueError("Runtime cleanup journal binding changed")
    current = cf.stack(clients("cloudformation"), entry["stack_id"])
    if current is None or current.get("StackStatus") == "DELETE_COMPLETE":
        if not retained.get("requested"):
            raise ValueError("Runtime stack was removed outside the approved transaction")
        verify_service_residuals(clients)
        verify_asset(directory, packet, plan, clients)
        if cf.stack(clients("cloudformation"), STACK_NAME) is not None:
            raise ValueError("Failed runtime stack name remains reserved")
        journal.record(operation, completed=True)
        report.checkpoint("admin_verify")
        return
    verify_residuals(directory, plan, clients)
    verify_asset(directory, packet, plan, clients)
    if current["StackStatus"] == "ROLLBACK_COMPLETE":
        if retained.get("requested"):
            raise RuntimeError("Previous runtime cleanup outcome is unknown; no blind retry")
        journal.record(operation, **binding, requested=True)
        report.checkpoint("admin_apply")
        clients("cloudformation").delete_stack(
            StackName=entry["stack_id"], ClientRequestToken=token
        )
    elif current["StackStatus"] == "DELETE_IN_PROGRESS":
        if not retained.get("requested"):
            raise ValueError("Runtime cleanup was started outside the approved transaction")
    else:
        raise ValueError("Runtime cleanup target state changed")
    report.checkpoint("admin_wait")
    _wait_deleted(clients("cloudformation"), entry["stack_id"], report, time.monotonic() + 900)
    if cf.stack(clients("cloudformation"), STACK_NAME) is not None:
        raise ValueError("Failed runtime stack name remains reserved")
    verify_asset(directory, packet, plan, clients)
    journal.record(operation, completed=True)
    report.checkpoint("admin_verify")


def run(directory: Path, revision: str, profile: str, packet_sha: str, plan_sha: str) -> int:
    from scripts.release_commissioning import AdminReport, _admin_clients, _admin_lock

    require_source(revision)
    packet, plan = approved_failure(directory, packet_sha, plan_sha)
    report = None
    try:
        with _admin_lock(directory):
            report = AdminReport(
                directory / "admin-operation.json", "admin-runtime-failure-cleanup", revision
            )
            report.checkpoint("admin_preflight")
            clients = _admin_clients(profile, {"authority": packet["authority"]})
            report.stack(STACK_NAME, plan["change_sets"][0]["change_set_name"])
            cleanup(directory, packet, plan, clients, report)
    except BlockingIOError:
        print(json.dumps({"completed": False, "applied": False, "busy": True}))
        return 1
    except Exception as error:
        if report is None:
            raise
        report.finish(error)
        print(
            json.dumps(
                {
                    "completed": False,
                    "applied": None,
                    "outcome": "incomplete",
                    "error_type": report.data["error_type"],
                }
            )
        )
        return 1
    report.finish()
    print(json.dumps({"completed": True, "deleted": True, "asset_preserved": True}))
    return 0
