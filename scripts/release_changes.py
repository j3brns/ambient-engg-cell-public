"""Bounded CloudFormation review and idempotency contracts for operational releases."""

import hashlib
import json
import time
from pathlib import Path

STACKS = {"CDKToolkit", "amb-sandbox", "amb-sandbox-MultiAgent", "ambient-agent-runtime"}
CAPABILITIES = ["CAPABILITY_NAMED_IAM"]


def admin_snapshot(cfn, entry: dict, previous: dict | None) -> dict:
    current = stack(cfn, entry["stack_id"])
    states = {"REVIEW_IN_PROGRESS"} if previous is None else {"CREATE_COMPLETE", "UPDATE_COMPLETE"}
    if (
        not current
        or current["StackId"] != entry["stack_id"]
        or current["StackStatus"] not in states
    ):
        raise ValueError("Administrator stack is not in its reviewed state")
    if current.get("RoleARN") != entry["role_arn"] or parameters(
        current.get("Parameters", [])
    ) != parameters(entry["parameters"]):
        raise ValueError("Administrator stack role or parameters changed")
    if previous is not None and template(cfn, entry["stack_id"]) != previous:
        raise ValueError("Existing administrator template changed")
    return current


def capabilities(name: str) -> list[str]:
    if name not in STACKS:
        raise ValueError("Unexpected release stack")
    return list(CAPABILITIES)


def validate_expansion(value) -> None:
    if isinstance(value, dict):
        if (
            "Transform" in value
            or "Fn::Transform" in value
            or value.get("Type") == "AWS::CloudFormation::Stack"
        ):
            raise ValueError("Release templates cannot contain transforms or nested stacks")
        for child in value.values():
            validate_expansion(child)
    elif isinstance(value, list):
        for child in value:
            validate_expansion(child)


def validate_capabilities(entry, observed) -> None:
    allowed = capabilities(entry["stack_name"])
    if sorted(entry["capabilities"]) != sorted(allowed) or sorted(
        observed.get("Capabilities", [])
    ) != sorted(allowed):
        raise ValueError("Unexpected change set capabilities")


def encoded(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def digest(value: object) -> str:
    return hashlib.sha256(encoded(value)).hexdigest()


def safe_file(directory: Path, relative: str) -> Path:
    if not isinstance(relative, str) or not relative or Path(relative).is_absolute():
        raise ValueError("Expected a relative release file")
    if ".." in Path(relative).parts:
        raise ValueError("Release file escapes its directory")
    path = directory.resolve()
    for part in Path(relative).parts:
        path /= part
        if path.is_symlink():
            raise ValueError("Release files cannot use symlinks")
    return path


def write_new(path: Path, value: object) -> None:
    data = encoded(value)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError("Refusing to replace a different release artifact")
        return
    with path.open("xb") as stream:
        stream.write(data)


def packet_hash(directory: Path, packet: dict) -> str:
    raw = (directory / "packet.json").read_bytes()
    if json.loads(raw) != packet:
        raise ValueError("Packet differs from its approved file")
    return hashlib.sha256(raw).hexdigest()


def verify_plan_files(directory: Path, plan: dict) -> None:
    for name, expected in plan["files"].items():
        if hashlib.sha256(safe_file(directory, name).read_bytes()).hexdigest() != expected:
            raise ValueError("Planned template changed")
    for change in plan["change_sets"]:
        if plan["files"].get(change["template"]) != change["template_sha256"]:
            raise ValueError("Change set template is not bound by the plan")


class Journal:
    """Persist intent before mutation; never infer failed/unknown requests are safe to repeat."""

    def __init__(self, directory: Path, packet_sha: str):
        self.path = directory / "transaction.json"
        self.data = {"packet_sha256": packet_sha, "operations": {}}
        if self.path.exists():
            loaded = json.loads(self.path.read_text())
            if loaded.get("packet_sha256") != packet_sha or not isinstance(
                loaded.get("operations"), dict
            ):
                raise ValueError("Transaction journal belongs to a different packet")
            self.data = loaded

    def entry(self, name: str) -> dict:
        value = self.data["operations"].get(name, {})
        if not isinstance(value, dict):
            raise ValueError("Malformed transaction operation")
        return value

    def record(self, operation: str, **values) -> None:
        self.data["operations"][operation] = {**self.entry(operation), **values}
        temporary = self.path.with_suffix(".tmp")
        temporary.write_bytes(encoded(self.data))
        temporary.replace(self.path)


def pages(
    client, operation: str, *, request_token="NextToken", response_token="NextToken", **arguments
):
    seen = set()
    while True:
        page = getattr(client, operation)(**arguments)
        yield page
        token = page.get(response_token)
        if not token:
            return
        if token in seen or len(seen) >= 999:
            raise ValueError("Provider pagination did not advance")
        seen.add(token)
        arguments[request_token] = token


def missing(error: Exception) -> bool:
    detail = getattr(error, "response", {}).get("Error", {})
    return detail.get("Code") in {"NoSuchKey", "NotFound", "404", "ChangeSetNotFound"} or (
        detail.get("Code") == "ValidationError" and "does not exist" in detail.get("Message", "")
    )


def stack(cfn, name: str) -> dict | None:
    try:
        values = cfn.describe_stacks(StackName=name)["Stacks"]
    except Exception as error:
        if missing(error):
            return None
        raise
    if len(values) != 1:
        raise ValueError("Expected one immutable stack")
    return values[0]


def parameters(values: list) -> dict:
    result = {}
    for item in values:
        key = item["ParameterKey"]
        if key in result:
            raise ValueError("Duplicate stack parameter")
        result[key] = {
            name: item[name] for name in ("ParameterValue", "ResolvedValue") if name in item
        }
    return result


def template(cfn, stack_id: str, change_id: str | None = None) -> dict:
    args = {"StackName": stack_id, "TemplateStage": "Original"}
    if change_id:
        args["ChangeSetName"] = change_id
    value = cfn.get_template(**args)["TemplateBody"]
    return json.loads(value) if isinstance(value, str) else value


def snapshot_matches(directory: Path, cfn, snapshot: dict, require_stable=True) -> dict:
    current = stack(cfn, snapshot["stack_id"])
    if current is None or current["StackId"] != snapshot["stack_id"]:
        raise ValueError("Stack identity changed")
    if require_stable and current["StackStatus"] not in {"CREATE_COMPLETE", "UPDATE_COMPLETE"}:
        raise ValueError("Existing stack is not stable")
    if current.get("RoleARN") != snapshot.get("role_arn"):
        raise ValueError("CloudFormation execution role changed")
    if parameters(current.get("Parameters", [])) != parameters(snapshot.get("parameters", [])):
        raise ValueError("Stack parameters changed")
    if template(cfn, current["StackId"]) != json.loads(
        safe_file(directory, snapshot["template"]).read_text()
    ):
        raise ValueError("Live template changed since preparation")
    return current


def role_ids_match(clients, packet: dict) -> None:
    checks = {}
    for snapshot in packet["snapshots"].values():
        checks.update(snapshot.get("role_ids", {}))
    runtime = packet["runtime"]
    for key, role_id in runtime.get("caller_role_ids", {}).items():
        checks[runtime["callers"][key]] = role_id
    for arn, expected in checks.items():
        role = clients("iam").get_role(RoleName=arn.rsplit("/", 1)[-1])["Role"]
        if role["Arn"] != arn or role["RoleId"] != expected:
            raise ValueError("A reviewed role was replaced")


def describe_change(cfn, stack_id: str, change_id: str) -> dict | None:
    result = None
    try:
        for page in pages(
            cfn,
            "describe_change_set",
            StackName=stack_id,
            ChangeSetName=change_id,
            IncludePropertyValues=False,
        ):
            if result is None:
                result = {
                    k: v
                    for k, v in page.items()
                    if k not in {"Changes", "NextToken", "ResponseMetadata", "StatusReason"}
                }
                result["Changes"] = []
            identity = {
                k: v
                for k, v in page.items()
                if k not in {"Changes", "NextToken", "ResponseMetadata", "StatusReason"}
            }
            if identity != {k: v for k, v in result.items() if k != "Changes"}:
                raise ValueError("Change set changed during pagination")
            result["Changes"].extend(page.get("Changes", []))
    except Exception as error:
        if result is None and missing(error):
            return None
        raise
    return result


def bounded_changes(changes: list) -> list:
    """Keep full paged structure but exclude provider property payload/context fields."""
    result = []
    keys = {
        "Action",
        "LogicalResourceId",
        "PhysicalResourceId",
        "ResourceType",
        "Replacement",
        "Scope",
        "PolicyAction",
    }
    for item in changes:
        if item.get("Type") != "Resource":
            raise ValueError("Unexpected change set entry")
        source = item["ResourceChange"]
        value = {key: source[key] for key in keys if key in source}
        value["Details"] = [
            {
                "Target": {
                    k: v
                    for k, v in detail["Target"].items()
                    if k
                    in {"Attribute", "Name", "RequiresRecreation", "Path", "AttributeChangeType"}
                },
                **{
                    k: detail[k]
                    for k in ("Evaluation", "ChangeSource", "CausingEntity")
                    if k in detail
                },
            }
            for detail in source.get("Details", [])
        ]
        result.append({"Type": "Resource", "ResourceChange": value})
    return sorted(result, key=lambda item: item["ResourceChange"]["LogicalResourceId"])


def inspect_identity(cfn, entry: dict, desired: dict) -> dict:
    observed = describe_change(cfn, entry["stack_id"], entry["change_set_id"])
    if observed is None or observed["Status"] != "CREATE_COMPLETE":
        raise ValueError("Change set is missing or did not prepare successfully")
    if observed["StackId"] != entry["stack_id"] or observed["StackName"] != entry["stack_name"]:
        raise ValueError("Change set is for a different stack")
    if (
        observed["ChangeSetName"] != entry["change_set_name"]
        or observed["ChangeSetId"] != entry["change_set_id"]
    ):
        raise ValueError("Change set name changed")
    validate_capabilities(entry, observed)
    validate_expansion(desired)
    if parameters(observed.get("Parameters", [])) != parameters(entry["parameters"]):
        raise ValueError("Change set parameters differ from review")
    if template(cfn, entry["stack_id"], entry["change_set_id"]) != desired:
        raise ValueError("Full change set template differs from review")
    current = stack(cfn, entry["stack_id"])
    if (
        current is None
        or current.get("RoleARN") != entry["role_arn"]
        or current["StackId"] != entry["stack_id"]
    ):
        raise ValueError("Stack or execution role changed")
    return observed


def _in_scope(change, expected, resources, old_resources, allow_conditional) -> bool:
    logical = change["ResourceChange"]["LogicalResourceId"]
    return logical in expected or bool(
        old_resources
        and allow_conditional
        and allow_conditional(change["ResourceChange"], resources, old_resources, expected)
    )


def _validate_scope_change(
    change, resources, previous, old_resources, expected, allow_conditional
) -> None:
    logical = change["LogicalResourceId"]
    if change["ResourceType"] != resources[logical]["Type"]:
        raise ValueError("Changed resource type differs")
    if previous is None:
        if change["Action"] != "Add":
            raise ValueError("Runtime creation must contain additions only")
        return
    if change["Action"] != "Modify":
        raise ValueError("Update contains deletion, replacement or addition")
    conditional = change.get("Replacement") != "False" or any(
        detail["Target"].get("RequiresRecreation") not in (None, "Never")
        for detail in change["Details"]
    )
    if conditional and not (
        allow_conditional and allow_conditional(change, resources, old_resources, expected)
    ):
        raise ValueError("Resource property may require recreation")


def inspect_scope(changes, desired, previous, allow_conditional=None) -> None:
    resources = desired["Resources"]
    if previous is not None and set(resources) != set(previous["Resources"]):
        raise ValueError("Resource inventory changed")
    expected = (
        set(resources)
        if previous is None
        else {name for name in resources if resources[name] != previous["Resources"][name]}
    )
    if not changes:
        raise ValueError("Unexpected or empty resource change scope")
    old_resources = previous["Resources"] if previous is not None else None
    if any(
        not _in_scope(change, expected, resources, old_resources, allow_conditional)
        for change in changes
    ):
        raise ValueError("Unexpected or empty resource change scope")
    ids = [item["ResourceChange"]["LogicalResourceId"] for item in changes]
    if len(set(ids)) != len(ids) or (previous is None and set(ids) != expected):
        raise ValueError("Incomplete or duplicate change inventory")
    for item in changes:
        _validate_scope_change(
            item["ResourceChange"], resources, previous, old_resources, expected, allow_conditional
        )


def inspect_toolkit(entry, changes) -> None:
    if entry["stack_name"] == "CDKToolkit" and (
        len(changes) != 1
        or changes[0]["ResourceChange"]["LogicalResourceId"] != "SandboxApplicationBoundary"
        or changes[0]["ResourceChange"].get("Scope") != ["Properties"]
        or any(
            d["Target"].get("Name") != "PolicyDocument"
            for d in changes[0]["ResourceChange"]["Details"]
        )
    ):
        raise ValueError("Toolkit update is not boundary-only")


def inspect_change(
    cfn, entry: dict, desired: dict, previous: dict | None, allow_conditional=None
) -> dict:
    observed = inspect_identity(cfn, entry, desired)
    changes = bounded_changes(observed["Changes"])
    inspect_scope(changes, desired, previous, allow_conditional)
    inspect_toolkit(entry, changes)
    if "changes" in entry and changes != entry["changes"]:
        raise ValueError("Live change details differ from approved plan")
    return {"changes": changes, "execution_status": observed["ExecutionStatus"]}


def wait_prepared(cfn, stack_id: str, change_id: str, deadline: float) -> dict:
    while time.monotonic() < deadline:
        result = describe_change(cfn, stack_id, change_id)
        if result and result["Status"] == "CREATE_COMPLETE":
            return result
        if result and result["Status"] not in {"CREATE_PENDING", "CREATE_IN_PROGRESS"}:
            raise RuntimeError("Change set preparation failed; inspect retained operation")
        time.sleep(2)
    raise TimeoutError("Change set preparation outcome is incomplete")


def execution_seen(cfn, stack_id: str, request_token: str) -> bool:
    return any(
        event.get("ClientRequestToken") == request_token
        for page in pages(cfn, "describe_stack_events", StackName=stack_id)
        for event in page["StackEvents"]
    )


def wait_stack(cfn, stack_id: str, goal: str, report, deadline: float) -> None:
    while time.monotonic() < deadline:
        current = stack(cfn, stack_id)
        report.observe(stack=current)
        if current is None:
            raise RuntimeError("Owned stack disappeared")
        if current["StackStatus"] == goal:
            return
        if current["StackStatus"] not in {
            "CREATE_IN_PROGRESS",
            "UPDATE_IN_PROGRESS",
            "UPDATE_COMPLETE_CLEANUP_IN_PROGRESS",
        }:
            raise RuntimeError("Stack failed or entered rollback; no automatic retry")
        time.sleep(10)
    raise TimeoutError("Stack outcome remains incomplete")
