"""Administrator-only commissioning and boundary changes; approval/authentication are CLI gates."""

import copy
import hashlib
import json
import re
import time
from pathlib import Path

from scripts import release_changes as cf

ADMIN_STACK = "ambient-release-commissioning"
SLR_NAME = "AWSServiceRoleForBedrockAgentCoreRuntimeIdentity"
SLR_SERVICE = "runtime-identity.bedrock-agentcore.amazonaws.com"
KINDS = {
    "commissioning": (3, "commissioning.json", "inputs/commissioning-template.json", ADMIN_STACK),
    "boundary": (2, "admin-boundary.json", "inputs/desired-template.json", "CDKToolkit"),
}


def _load(directory: Path, name: str) -> tuple[dict, bytes]:
    with cf.safe_file(directory, name).open("rb") as stream:
        raw = stream.read(2_000_001)
    if len(raw) > 2_000_000:
        raise ValueError("Administrator input exceeds review limit")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("Administrator input must be an object")
    return value, raw


def _authority(kind: str, review: dict) -> dict:
    from scripts.release_settings import authority_binding

    names = ("authority_mode", "source_role_arn", "source_role_id")
    value = (
        {key: review.get(key) for key in names}
        if kind == "commissioning"
        else review.get("authority")
    )
    if not isinstance(value, dict) or set(value) != set(names) or value != authority_binding():
        raise ValueError("Administrator source authority differs")
    if value["authority_mode"] != "local-sso":
        raise ValueError("Administrator operations require local SSO")
    return value


def _input(kind: str, directory: Path, review: dict) -> tuple[str, dict, dict | None]:
    if kind not in KINDS:
        raise ValueError("Unknown administrator operation")
    schema, manifest, desired_name, _ = KINDS[kind]
    saved, raw = _load(directory, manifest)
    _review_identity(review, saved, schema)
    _authority(kind, review)
    _review_files(directory, review, desired_name)
    desired, template_bytes = _load(directory, desired_name)
    if len(template_bytes) > 51200:
        raise ValueError("Administrator template exceeds direct TemplateBody limit")
    cf.validate_expansion(desired)
    previous = None
    if kind == "commissioning":
        from infrastructure.release_commissioning import validate_admin_template

        settings, _ = _load(directory, "inputs/settings.json")
        validate_admin_template(desired, settings)
        _identities(desired, settings, review["account"])
    else:
        if review.get("use_previous_parameters") is not True:
            raise ValueError("Boundary updates must preserve parameters")
        previous, _ = _load(directory, "inputs/existing-template.json")
        _boundary_delta(previous, desired)
        for key, value in (
            ("existing_template_sha256", previous),
            ("desired_template_sha256", desired),
        ):
            if review.get(key) != cf.digest(value):
                raise ValueError("Boundary template fingerprint differs")
    return hashlib.sha256(raw).hexdigest(), desired, previous


def _review_identity(review: dict, saved: dict, schema: int) -> None:
    if saved != review or review.get("schema") != schema:
        raise ValueError("Administrator review differs from its file")
    if (
        not re.fullmatch(r"[0-9a-f]{40}", review.get("source_revision", ""))
        or not re.fullmatch(r"[0-9]{12}", review.get("account", ""))
        or review.get("region") != "us-east-1"
    ):
        raise ValueError("Invalid administrator source or target")


def _review_files(directory: Path, review: dict, required: str) -> None:
    files = review.get("files")
    if not isinstance(files, dict) or required not in files:
        raise ValueError("Administrator input inventory is missing")
    for name, expected in files.items():
        if (
            not name.startswith("inputs/")
            or hashlib.sha256(cf.safe_file(directory, name).read_bytes()).hexdigest() != expected
        ):
            raise ValueError("Administrator reviewed input changed")


def _identities(template: dict, settings: dict, account: str) -> dict:
    runtime = settings["permissions"]["runtime_name"]
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,47}", runtime):
        raise ValueError("Invalid commissioning runtime name")
    expected = {
        (f"ambient-release-{a}", "/ambient-release/")
        for a in ("prepare", "plan", "apply", "verify")
    }
    role_names = expected | {(f"{runtime}-execution", "/ambient-agent-runtime/")}
    policy_names = {(n + "-boundary", p) for n, p in expected} | {
        (f"{runtime}-boundary", "/ambient-agent-runtime/")
    }
    found_roles, found_policies, identifiers = set(), set(), {}
    resources = template.get("Resources", {})
    if len(resources) != 11 or template.get("Parameters"):
        raise ValueError("Commissioning must create exactly the reviewed eleven identities")
    for logical, resource in resources.items():
        props, kind = resource.get("Properties", {}), resource.get("Type")
        if kind == "AWS::IAM::Role":
            identity = (props.get("RoleName"), props.get("Path", "/"))
            if identity not in role_names or identity in found_roles:
                raise ValueError("Unexpected commissioning role")
            found_roles.add(identity)
            identifiers[logical] = (
                kind,
                identity[0],
                f"arn:aws:iam::{account}:role{identity[1]}{identity[0]}",
            )
        elif kind == "AWS::IAM::ManagedPolicy":
            identity = (props.get("ManagedPolicyName"), props.get("Path", "/"))
            if identity not in policy_names or identity in found_policies:
                raise ValueError("Unexpected commissioning policy")
            found_policies.add(identity)
            identifiers[logical] = (
                kind,
                identity[0],
                f"arn:aws:iam::{account}:policy{identity[1]}{identity[0]}",
            )
        elif kind == "AWS::IAM::ServiceLinkedRole" and props == {"AWSServiceName": SLR_SERVICE}:
            identifiers[logical] = (
                kind,
                SLR_NAME,
                f"arn:aws:iam::{account}:role/aws-service-role/{SLR_SERVICE}/{SLR_NAME}",
            )
        else:
            raise ValueError("Unreviewed commissioning resource")
    if found_roles != role_names or found_policies != policy_names:
        raise ValueError("Incomplete commissioning identity inventory")
    return identifiers


def _boundary_delta(previous: dict, desired: dict) -> None:
    left, right = copy.deepcopy(previous), copy.deepcopy(desired)
    old = left["Resources"]["SandboxApplicationBoundary"]
    new = right["Resources"]["SandboxApplicationBoundary"]
    if old["Type"] != "AWS::IAM::ManagedPolicy" or new["Type"] != old["Type"]:
        raise ValueError("Unexpected boundary resource type")
    before = old["Properties"].pop("PolicyDocument")
    after = new["Properties"].pop("PolicyDocument")
    if before == after or left != right:
        raise ValueError("Administrator update is not solely the boundary document")
    cf.validate_expansion(previous)


def _arn(value: str, kind: str, account: str, name: str | None = None) -> None:
    suffix = re.escape(name) if name else r"[A-Za-z0-9-]+"
    if not isinstance(value, str) or not re.fullmatch(
        rf"arn:aws:cloudformation:us-east-1:{account}:{kind}/{suffix}/[A-Za-z0-9-]+", value
    ):
        raise ValueError("Unexpected immutable CloudFormation identity")


def _journal(directory: Path, review_sha: str):
    path = cf.safe_file(directory, "admin-state")
    path.mkdir(exist_ok=True)
    return cf.Journal(path, review_sha)


def _absent_identities(directory: Path, review: dict, desired: dict, clients) -> None:
    settings, _ = _load(directory, "inputs/settings.json")
    for kind, name, arn in _identities(desired, settings, review["account"]).values():
        try:
            if kind == "AWS::IAM::ManagedPolicy":
                clients("iam").get_policy(PolicyArn=arn)
            else:
                clients("iam").get_role(RoleName=name)
        except Exception as error:
            if getattr(error, "response", {}).get("Error", {}).get("Code") != "NoSuchEntity":
                raise
        else:
            raise ValueError("Commissioning identity already exists; no adoption")


def _snapshot(cfn, entry: dict, previous: dict | None) -> dict:
    current = cf.stack(cfn, entry["stack_id"])
    goal = "REVIEW_IN_PROGRESS" if previous is None else "UPDATE_COMPLETE"
    if current is None or current["StackId"] != entry["stack_id"] or current["StackStatus"] != goal:
        raise ValueError("Administrator stack is not in its reviewed state")
    if current.get("RoleARN") != entry["role_arn"] or cf.parameters(
        current.get("Parameters", [])
    ) != cf.parameters(entry["parameters"]):
        raise ValueError("Administrator stack role or parameters changed")
    if previous is not None and cf.template(cfn, entry["stack_id"]) != previous:
        raise ValueError("Existing toolkit template changed")
    return current


def _inspect(cfn, entry: dict, desired: dict, previous: dict | None) -> dict:
    value = cf.describe_change(cfn, entry["stack_id"], entry["change_set_id"])
    if value is None or value["Status"] != "CREATE_COMPLETE":
        raise ValueError("Administrator change set is not prepared")
    _inspect_identity(cfn, entry, desired, value)
    changes = cf.bounded_changes(value["Changes"])
    cf.inspect_scope(changes, desired, previous)
    if previous is not None:
        _inspect_boundary(entry, changes)
    if "changes" in entry and entry["changes"] != changes:
        raise ValueError("Administrator change details differ from plan")
    return {"changes": changes, "execution_status": value["ExecutionStatus"]}


def _inspect_identity(cfn, entry: dict, desired: dict, value: dict) -> None:
    for key, expected in (
        ("StackId", entry["stack_id"]),
        ("StackName", entry["stack_name"]),
        ("ChangeSetId", entry["change_set_id"]),
        ("ChangeSetName", entry["change_set_name"]),
    ):
        if value.get(key) != expected:
            raise ValueError("Administrator change-set identity changed")
    if sorted(value.get("Capabilities", [])) != ["CAPABILITY_NAMED_IAM"]:
        raise ValueError("Unexpected administrator capabilities")
    if cf.parameters(value.get("Parameters", [])) != cf.parameters(entry["parameters"]):
        raise ValueError("Administrator change-set parameters changed")
    if cf.template(cfn, entry["stack_id"], entry["change_set_id"]) != desired:
        raise ValueError("Administrator change-set template changed")
    current = cf.stack(cfn, entry["stack_id"])
    if (
        current is None
        or current["StackId"] != entry["stack_id"]
        or current.get("RoleARN") != entry["role_arn"]
    ):
        raise ValueError("Administrator execution identity changed")


def _inspect_boundary(entry: dict, changes: list) -> None:
    cf.inspect_toolkit(entry, changes)
    if (
        len(changes) != 1
        or not changes[0]["ResourceChange"]["Details"]
        or any(
            d["Target"].get("RequiresRecreation") != "Never" or d["Evaluation"] != "Static"
            for d in changes[0]["ResourceChange"]["Details"]
        )
    ):
        raise ValueError("Boundary change is not statically in place")


def check_plan(kind: str, directory: Path, review: dict, plan: dict) -> tuple[dict, dict | None]:
    review_sha, desired, previous = _input(kind, directory, review)
    expected = {
        "schema": 1,
        "kind": kind,
        "review_sha256": review_sha,
        "source_revision": review["source_revision"],
        "account": review["account"],
        "region": review["region"],
        "authority": _authority(kind, review),
        "stack_name": KINDS[kind][3],
        "change_type": "CREATE" if kind == "commissioning" else "UPDATE",
        "template": KINDS[kind][2],
        "template_sha256": review["files"][KINDS[kind][2]],
        "previous_template": None if kind == "commissioning" else "inputs/existing-template.json",
        "parameters": [] if kind == "commissioning" else review["parameters"],
        "role_arn": None if kind == "commissioning" else review["role_arn"],
        "capabilities": ["CAPABILITY_NAMED_IAM"],
        "change_set_name": f"ambient-admin-{kind}-{review_sha[:32]}",
        "create_client_token": f"ambient-admin-{kind}-{review_sha[:32]}",
    }
    if set(plan) != set(expected) | {"stack_id", "change_set_id", "changes"} or any(
        plan.get(k) != v for k, v in expected.items()
    ):
        raise ValueError("Administrator plan binding differs from review")
    _arn(plan["stack_id"], "stack", review["account"], expected["stack_name"])
    _arn(plan["change_set_id"], "changeSet", review["account"], expected["change_set_name"])
    if kind == "boundary" and plan["stack_id"] != review["stack_id"]:
        raise ValueError("Toolkit stack identity differs from review")
    cf.inspect_scope(plan["changes"], desired, previous)
    if previous is not None:
        cf.inspect_toolkit(plan, plan["changes"])
    return desired, previous


def plan(kind: str, directory: Path, review: dict, clients, report) -> dict:
    review_sha, desired, previous = _input(kind, directory, review)
    cfn = clients("cloudformation")
    report.checkpoint("admin_preflight")
    if kind == "boundary":
        _verify_toolkit_authorization(directory, review, desired, clients, completed=False)
    journal = _journal(directory, review_sha)
    path = cf.safe_file(directory, "admin-plan.json")
    if path.exists():
        result, _ = _load(directory, "admin-plan.json")
        check_plan(kind, directory, review, result)
        if _inspect(cfn, result, desired, previous)["execution_status"] != "AVAILABLE":
            raise ValueError("Existing administrator plan is no longer pending")
        _snapshot(cfn, result, previous)
        return result
    name = KINDS[kind][3]
    change_name = f"ambient-admin-{kind}-{review_sha[:32]}"
    result = {
        "schema": 1,
        "kind": kind,
        "review_sha256": review_sha,
        "source_revision": review["source_revision"],
        "account": review["account"],
        "region": review["region"],
        "authority": _authority(kind, review),
        "stack_name": name,
        "stack_id": review.get("stack_id", name),
        "change_set_name": change_name,
        "change_set_id": change_name,
        "change_type": "CREATE" if previous is None else "UPDATE",
        "create_client_token": change_name,
        "template": KINDS[kind][2],
        "template_sha256": review["files"][KINDS[kind][2]],
        "previous_template": None if previous is None else "inputs/existing-template.json",
        "parameters": [] if previous is None else review["parameters"],
        "role_arn": None if previous is None else review["role_arn"],
        "capabilities": ["CAPABILITY_NAMED_IAM"],
    }
    _prepare(cfn, clients, directory, review, result, desired, previous, journal, report)
    check_plan(kind, directory, review, result)
    cf.write_new(path, result)
    return result


def _prepare(cfn, clients, directory, review, entry, desired, previous, journal, report) -> None:
    intent = journal.entry("create")
    if intent:
        if intent.get("token") != entry["create_client_token"]:
            raise ValueError("Administrator preparation journal differs")
        value = cf.describe_change(
            cfn,
            intent.get("stack_id", entry["stack_id"]),
            intent.get("change_set_id", entry["change_set_name"]),
        )
        if value is None:
            raise RuntimeError("Preparation outcome unknown; no blind retry")
        entry.update(stack_id=value["StackId"], change_set_id=value["ChangeSetId"])
    else:
        if previous is None:
            if cf.stack(cfn, entry["stack_name"]) is not None:
                raise ValueError("Commissioning stack already exists; no adoption")
            _absent_identities(directory, review, desired, clients)
        else:
            _snapshot(cfn, entry, previous)
        journal.record("create", requested=True, token=entry["create_client_token"])
        report.stack(entry["stack_name"], entry["change_set_name"])
        report.checkpoint("admin_plan")
        request = {
            "StackName": entry["stack_id"],
            "ChangeSetName": entry["change_set_name"],
            "ChangeSetType": entry["change_type"],
            "TemplateBody": cf.safe_file(directory, entry["template"]).read_text(),
            "Capabilities": entry["capabilities"],
            "ClientToken": entry["create_client_token"],
            "Parameters": [
                {"ParameterKey": p["ParameterKey"], "UsePreviousValue": True}
                for p in entry["parameters"]
            ],
        }
        if entry["role_arn"]:
            request["RoleARN"] = entry["role_arn"]
        response = cfn.create_change_set(**request)
        entry.update(stack_id=response["StackId"], change_set_id=response["Id"])
        journal.record("create", stack_id=entry["stack_id"], change_set_id=entry["change_set_id"])
    report.stack(entry["stack_name"], entry["change_set_name"])
    report.observe(change={"StackId": entry["stack_id"], "ChangeSetId": entry["change_set_id"]})
    cf.wait_prepared(cfn, entry["stack_id"], entry["change_set_id"], time.monotonic() + 300)
    result = _inspect(cfn, entry, desired, previous)
    if result["execution_status"] != "AVAILABLE":
        raise ValueError("Administrator plan must remain unexecuted")
    _snapshot(cfn, entry, previous)
    entry["changes"] = result["changes"]


def apply(kind: str, directory: Path, review: dict, plan: dict, clients, report) -> None:
    desired, previous = check_plan(kind, directory, review, plan)
    saved, _ = _load(directory, "admin-plan.json")
    if saved != plan:
        raise ValueError("Administrator plan differs from its immutable file")
    cfn = clients("cloudformation")
    journal = _journal(directory, plan["review_sha256"])
    observed = _inspect(cfn, plan, desired, previous)
    token = "ambient-admin-exec-" + cf.digest(plan)[:40]
    intent = journal.entry("execute")
    if intent and (
        intent.get("token") != token or intent.get("change_set_id") != plan["change_set_id"]
    ):
        raise ValueError("Administrator execution journal differs")
    report.stack(plan["stack_name"], plan["change_set_name"])
    report.observe(change={"StackId": plan["stack_id"], "ChangeSetId": plan["change_set_id"]})
    if observed["execution_status"] == "AVAILABLE":
        if intent:
            raise RuntimeError("Execution outcome unknown; no blind retry")
        _snapshot(cfn, plan, previous)
        if previous is None:
            _absent_identities(directory, review, desired, clients)
        journal.record("execute", requested=True, token=token, change_set_id=plan["change_set_id"])
        report.checkpoint("admin_apply")
        cfn.execute_change_set(
            StackName=plan["stack_id"],
            ChangeSetName=plan["change_set_id"],
            ClientRequestToken=token,
        )
    elif observed["execution_status"] not in {
        "EXECUTE_IN_PROGRESS",
        "EXECUTE_COMPLETE",
    } or not cf.execution_seen(cfn, plan["stack_id"], token):
        raise ValueError("Execution cannot be attributed to this administrator plan")
    report.checkpoint("admin_wait")
    cf.wait_stack(
        cfn,
        plan["stack_id"],
        "CREATE_COMPLETE" if previous is None else "UPDATE_COMPLETE",
        report,
        time.monotonic() + 1800,
    )
    _verify(kind, directory, review, plan, desired, clients, report)
    journal.record("execute", completed=True)


def _verify(kind, directory, review, plan, desired, clients, report) -> None:
    cfn = clients("cloudformation")
    current = cf.stack(cfn, plan["stack_id"])
    if (
        current is None
        or current["StackId"] != plan["stack_id"]
        or current.get("RoleARN") != plan["role_arn"]
    ):
        raise ValueError("Administrator result identity changed")
    if (
        cf.parameters(current.get("Parameters", [])) != cf.parameters(plan["parameters"])
        or cf.template(cfn, plan["stack_id"]) != desired
    ):
        raise ValueError("Administrator result differs from approved plan")
    report.checkpoint("admin_verify")
    metadata = {}
    if kind == "commissioning":
        settings, _ = _load(directory, "inputs/settings.json")
        expected = _identities(desired, settings, review["account"])
        resources = [
            r
            for p in cf.pages(cfn, "list_stack_resources", StackName=plan["stack_id"])
            for r in p["StackResourceSummaries"]
        ]
        if {r["LogicalResourceId"] for r in resources} != set(expected):
            raise ValueError("Commissioned identity inventory differs")
        for resource in resources:
            kind_name, name, arn = expected[resource["LogicalResourceId"]]
            if resource["ResourceType"] != kind_name or resource["PhysicalResourceId"] != (
                arn if kind_name == "AWS::IAM::ManagedPolicy" else name
            ):
                raise ValueError("Commissioned physical identity differs")
            if kind_name != "AWS::IAM::ManagedPolicy":
                role = clients("iam").get_role(RoleName=name)["Role"]
                if role["Arn"] != arn or not re.fullmatch(r"AROA[A-Z0-9]{17}", role["RoleId"]):
                    raise ValueError("Commissioned role metadata differs")
                metadata[name] = {"arn": arn, "role_id": role["RoleId"]}
    else:
        _verify_toolkit_authorization(directory, review, desired, clients, completed=True)
        live_iam_verified = True
    if kind == "commissioning":
        live_iam_verified = False
    value = {
        "completed": True,
        "kind": kind,
        "stack_id": plan["stack_id"],
        "template_matches": True,
        "parameters_preserved": True,
        "role_metadata": metadata,
        "live_iam_authorization_verified": live_iam_verified,
    }
    path = cf.safe_file(directory, "admin-verification.json")
    temporary = path.with_suffix(".tmp")
    temporary.write_bytes(cf.encoded(value))
    temporary.replace(path)


def _verify_toolkit_authorization(directory, review, desired, clients, completed: bool) -> None:
    from scripts.release_authorization import (
        capture_authorization,
        compare_authorization,
        validate_authorization,
    )
    from scripts.release_live import physical_resources

    snapshot, _ = _load(directory, "inputs/toolkit-snapshot.json")
    expected, _ = _load(directory, "inputs/toolkit-authorization.json")
    identity, _ = _load(directory, "inputs/release-identity.json")
    validate_authorization(expected, review["account"])
    resources = physical_resources(clients("cloudformation"), review["stack_id"])
    if sorted(resources, key=lambda value: value["logical_id"]) != sorted(
        snapshot["resources"], key=lambda value: value["logical_id"]
    ):
        raise ValueError("Toolkit physical resource identities changed")
    if completed:
        boundary = identity["application_boundary_arn"]
        if boundary not in expected["policies"]:
            raise ValueError("Toolkit boundary is absent from the approved snapshot")
        expected["policies"][boundary] = {
            "version": None,
            "document": desired["Resources"]["SandboxApplicationBoundary"]["Properties"][
                "PolicyDocument"
            ],
        }
    actual = capture_authorization(clients, resources, review["account"])
    compare_authorization(actual, expected)
