"""Read back administrator-owned toolkit authorization without provisioning effects."""

import copy
import hashlib
import json
import re
from pathlib import Path

from scripts import release_changes as cf

SLR_NAME = "AWSServiceRoleForBedrockAgentCoreRuntimeIdentity"
SLR_SERVICE = "runtime-identity.bedrock-agentcore.amazonaws.com"
SLR_POLICY = (
    "arn:aws:iam::aws:policy/aws-service-role/BedrockAgentCoreRuntimeIdentityServiceRolePolicy"
)


def apply_boundary(template: dict) -> tuple[str, dict]:
    values = [
        (logical, resource)
        for logical, resource in template["Resources"].items()
        if resource["Type"] == "AWS::IAM::ManagedPolicy"
        and resource.get("Properties", {}).get("ManagedPolicyName")
        == "ambient-release-apply-boundary"
    ]
    if len(values) != 1:
        raise ValueError("Apply boundary identity is absent or duplicated")
    return values[0]


def commissioning_delta(previous: dict, desired: dict) -> None:
    left, right = copy.deepcopy(previous), copy.deepcopy(desired)
    old_id, old = apply_boundary(left)
    new_id, new = apply_boundary(right)
    if old_id != new_id or old["Type"] != new["Type"]:
        raise ValueError("Apply boundary identity changed")
    before = old["Properties"].pop("PolicyDocument")
    after = new["Properties"].pop("PolicyDocument")
    if before == after or left != right:
        raise ValueError("Commissioning update is not solely the apply boundary document")
    cf.validate_expansion(previous)


def inspect_commissioning_update(desired: dict, changes: list) -> None:
    logical, _ = apply_boundary(desired)
    if len(changes) != 1:
        raise ValueError("Commissioning update has unexpected resource changes")
    change = changes[0]["ResourceChange"]
    details = change.get("Details", [])
    if (
        change.get("Action") != "Modify"
        or change.get("LogicalResourceId") != logical
        or change.get("ResourceType") != "AWS::IAM::ManagedPolicy"
        or change.get("Replacement") not in (False, "False")
        or change.get("Scope") != ["Properties"]
        or not details
        or any(
            item.get("Evaluation") != "Static"
            or item.get("Target", {}).get("Attribute") != "Properties"
            or item.get("Target", {}).get("Name") != "PolicyDocument"
            or item.get("Target", {}).get("RequiresRecreation") != "Never"
            for item in details
        )
    ):
        raise ValueError("Commissioning boundary change is not statically in place")


def _historical_commissioning(directory: Path, approved: str):
    from scripts.release_packet import inventory

    if not re.fullmatch(r"[0-9a-f]{64}", approved):
        raise ValueError("Historical commissioning approval required")
    update = (directory / "admin-commissioning-update.json").is_file()
    raw = (
        directory / ("admin-commissioning-update.json" if update else "commissioning.json")
    ).read_bytes()
    if hashlib.sha256(raw).hexdigest() != approved:
        raise ValueError("Historical commissioning approval mismatch")
    review = json.loads(raw)
    if review.get("schema") != (1 if update else 3) or review.get("files") != inventory(directory):
        raise ValueError("Historical commissioning packet changed")
    template = json.loads(
        (
            directory
            / ("inputs/desired-template.json" if update else "inputs/commissioning-template.json")
        ).read_text()
    )
    settings = json.loads((directory / "inputs/settings.json").read_text())
    authority = review.get("authority", review)
    if (
        review.get("account") != settings.get("permissions", {}).get("account")
        or authority.get("authority_mode") != "local-sso"
        or authority.get("source_role_arn") != settings.get("source_role_arn")
        or authority.get("source_role_id") != settings.get("source_role_id")
    ):
        raise ValueError("Historical commissioning authority changed")
    return review, template, settings


def _historical_plan(directory, approved, review_sha, old):
    from scripts.release_packet import canonical

    raw = (directory / "admin-plan.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != approved:
        raise ValueError("Historical commissioning plan approval mismatch")
    plan = json.loads(raw)
    changes = plan.get("changes", [])
    if plan.get("kind") == "commissioning-update":
        if (
            plan.get("change_type") != "UPDATE"
            or plan.get("review_sha256") != review_sha
            or plan.get("template_sha256") != hashlib.sha256(canonical(old)).hexdigest()
            or plan.get("parameters") != []
            or plan.get("role_arn") is not None
            or plan.get("stack_name") != "ambient-release-commissioning"
        ):
            raise ValueError("Historical commissioning update binding changed")
        inspect_commissioning_update(old, changes)
        return plan
    inventory = {
        change.get("ResourceChange", {}).get("LogicalResourceId"): change.get(
            "ResourceChange", {}
        ).get("ResourceType")
        for change in changes
    }
    if (
        plan.get("kind") != "commissioning"
        or plan.get("change_type") != "CREATE"
        or plan.get("review_sha256") != review_sha
        or plan.get("template_sha256") != hashlib.sha256(canonical(old)).hexdigest()
        or plan.get("parameters") != []
        or plan.get("role_arn") is not None
        or plan.get("stack_name") != "ambient-release-commissioning"
        or len(changes) != 11
        or inventory != {key: value["Type"] for key, value in old["Resources"].items()}
        or any(c.get("ResourceChange", {}).get("Action") != "Add" for c in changes)
    ):
        raise ValueError("Historical commissioning plan is not the approved creation")
    return plan


def prepare_commissioning_update(
    output, revision, previous, previous_sha, previous_plan_sha, desired, desired_sha
):
    from scripts.release_admin_operations import _identities
    from scripts.release_commissioning import verify
    from scripts.release_packet import canonical, inventory, require_source, unlinked

    require_source(revision)
    _, old, old_settings = _historical_commissioning(previous, previous_sha)
    new_review = verify(desired, revision, desired_sha)
    new = json.loads((desired / "inputs/commissioning-template.json").read_text())
    new_settings = json.loads((desired / "inputs/settings.json").read_text())
    if old_settings != new_settings:
        raise ValueError("Commissioning update changed settings or authority")
    _identities(old, old_settings, new_review["account"])
    old_id, _ = apply_boundary(old)
    new_id, new_boundary = apply_boundary(new)
    if old_id != new_id:
        raise ValueError("Apply boundary identity changed")
    # CDK compliance metadata can change independently of deployed properties.
    # Preserve the approved live template and transplant only the validated policy.
    proposed = copy.deepcopy(old)
    proposed["Resources"][old_id]["Properties"]["PolicyDocument"] = copy.deepcopy(
        new_boundary["Properties"]["PolicyDocument"]
    )
    commissioning_delta(old, proposed)
    from infrastructure.release_commissioning import validate_admin_template

    validate_admin_template(proposed, new_settings)
    new = proposed
    historical = _historical_plan(previous, previous_plan_sha, previous_sha, old)
    unlinked(output)
    if output.exists():
        raise ValueError("Use a fresh commissioning update review directory")
    output.mkdir(parents=True, mode=0o700)
    inputs = output / "inputs"
    inputs.mkdir()
    for name, value in (
        ("existing-template.json", old),
        ("desired-template.json", new),
        ("settings.json", new_settings),
        ("historical-plan.json", historical),
    ):
        (inputs / name).write_bytes(canonical(value))
    authority = {
        key: new_review[key] for key in ("authority_mode", "source_role_arn", "source_role_id")
    }
    review = {
        "schema": 1,
        "kind": "administrator_commissioning_update",
        "source_revision": revision,
        "account": new_review["account"],
        "region": "us-east-1",
        "authority": authority,
        "approved": False,
        "stack_id": historical["stack_id"],
        "parameters": [],
        "role_arn": None,
        "use_previous_parameters": True,
        "historical_review_sha256": previous_sha,
        "historical_plan_sha256": previous_plan_sha,
        "desired_review_sha256": desired_sha,
        "existing_template_sha256": hashlib.sha256(canonical(old)).hexdigest(),
        "desired_template_sha256": hashlib.sha256(canonical(new)).hexdigest(),
        "files": inventory(output),
        "scope": "ApplyBoundary.PolicyDocument only",
        "routine_execution_forbidden": True,
    }
    raw = canonical(review)
    (output / "admin-commissioning-update.json").write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


def verify_toolkit_authorization(directory, review, desired, clients, completed: bool) -> None:
    from scripts.release_authorization import (
        capture_authorization,
        compare_authorization,
        validate_authorization,
    )
    from scripts.release_live import physical_resources

    snapshot = _load(directory, "inputs/toolkit-snapshot.json")
    expected = _load(directory, "inputs/toolkit-authorization.json")
    identity = _load(directory, "inputs/release-identity.json")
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


def commissioning_identities(template, account):
    result = {}
    for logical, resource in template["Resources"].items():
        kind, props = resource["Type"], resource.get("Properties", {})
        if kind == "AWS::IAM::Role":
            name = props["RoleName"]
            arn = f"arn:aws:iam::{account}:role{props.get('Path', '/')}{name}"
        elif kind == "AWS::IAM::ManagedPolicy":
            name = props["ManagedPolicyName"]
            arn = (
                f"arn:aws:iam::{account}:policy{props.get('Path', '/')}{props['ManagedPolicyName']}"
            )
        elif kind == "AWS::IAM::ServiceLinkedRole" and props == {"AWSServiceName": SLR_SERVICE}:
            name = SLR_NAME
            arn = f"arn:aws:iam::{account}:role/aws-service-role/{SLR_SERVICE}/{SLR_NAME}"
        else:
            raise ValueError("Unexpected commissioning authorization resource")
        result[logical] = (kind, name, arn)
    return result


def commissioning_resources(template, account):
    """Resolve the exact physical IAM inventory without trusting a live baseline."""
    return [
        {
            "logical_id": logical,
            "physical_id": arn if kind == "AWS::IAM::ManagedPolicy" else name,
            "type": kind,
        }
        for logical, (kind, name, arn) in commissioning_identities(template, account).items()
    ]


def _policy_arn(template, logical, account):
    props = template["Resources"][logical]["Properties"]
    return f"arn:aws:iam::{account}:policy{props.get('Path', '/')}{props['ManagedPolicyName']}"


def _expected_commissioning(template, actual, account):
    from scripts.release_authorization import document

    expected = {"schema": 1, "account": account, "roles": {}, "policies": {}}
    for logical, resource in template["Resources"].items():
        props, kind = resource.get("Properties", {}), resource["Type"]
        if kind == "AWS::IAM::ManagedPolicy":
            arn = _policy_arn(template, logical, account)
            expected["policies"][arn] = {
                "version": actual["policies"][arn]["version"],
                "document": document(props["PolicyDocument"]),
            }
        elif kind == "AWS::IAM::Role":
            path, name = props.get("Path", "/"), props["RoleName"]
            arn = f"arn:aws:iam::{account}:role{path}{name}"
            boundary = props.get("PermissionsBoundary")
            boundary = _policy_arn(template, boundary["Ref"], account) if boundary else None
            attached = [
                _policy_arn(template, value["Ref"], account)
                for value in props.get("ManagedPolicyArns", [])
            ]
            expected["roles"][arn] = {
                "role_id": actual["roles"][arn]["role_id"],
                "path": path,
                "trust": document(props["AssumeRolePolicyDocument"]),
                "boundary": boundary,
                "attached": sorted(attached),
                "inline": {
                    value["PolicyName"]: document(value["PolicyDocument"])
                    for value in props.get("Policies", [])
                },
            }
        elif kind == "AWS::IAM::ServiceLinkedRole":
            path = f"/aws-service-role/{SLR_SERVICE}/"
            arn = f"arn:aws:iam::{account}:role{path}{SLR_NAME}"
            expected["roles"][arn] = {
                "role_id": actual["roles"][arn]["role_id"],
                "path": path,
                "trust": {
                    "Version": "2012-10-17",
                    "Statement": [
                        {
                            "Effect": "Allow",
                            "Principal": {"Service": SLR_SERVICE},
                            "Action": "sts:AssumeRole",
                        }
                    ],
                },
                "boundary": None,
                "attached": [SLR_POLICY],
                "inline": {},
            }
            expected["policies"][SLR_POLICY] = actual["policies"][SLR_POLICY]
    return expected


def commissioning_authorization(template, account, clients):
    """Capture and source-verify all eleven commissioned IAM resources."""
    from scripts.release_authorization import capture_authorization, compare_authorization
    from scripts.release_live import physical_resources

    identities = commissioning_identities(template, account)
    iam = clients("iam")
    for logical, (kind, name, _) in identities.items():
        if kind not in {"AWS::IAM::Role", "AWS::IAM::ServiceLinkedRole"}:
            continue
        expected_duration = (
            template["Resources"][logical].get("Properties", {}).get("MaxSessionDuration", 3600)
        )
        role = iam.get_role(RoleName=name)["Role"]
        if role.get("MaxSessionDuration") != expected_duration:
            raise ValueError("Commissioning role session duration changed")
    expected_resources = commissioning_resources(template, account)
    stack_id = clients("cloudformation").describe_stacks(StackName="ambient-release-commissioning")[
        "Stacks"
    ][0]["StackId"]
    actual_resources = physical_resources(clients("cloudformation"), stack_id)
    if sorted(actual_resources, key=lambda value: value["logical_id"]) != sorted(
        expected_resources, key=lambda value: value["logical_id"]
    ):
        raise ValueError("Commissioning physical resource identities changed")
    actual = capture_authorization(clients, actual_resources, account)
    compare_authorization(actual, _expected_commissioning(template, actual, account))
    return actual


def verify_commissioning_create(plan, expected, clients):
    resources = [
        resource
        for page in cf.pages(
            clients("cloudformation"), "list_stack_resources", StackName=plan["stack_id"]
        )
        for resource in page["StackResourceSummaries"]
    ]
    if {resource["LogicalResourceId"] for resource in resources} != set(expected):
        raise ValueError("Commissioned identity inventory differs")
    metadata = {}
    for resource in resources:
        kind, name, arn = expected[resource["LogicalResourceId"]]
        physical = arn if kind == "AWS::IAM::ManagedPolicy" else name
        if resource["ResourceType"] != kind or resource["PhysicalResourceId"] != physical:
            raise ValueError("Commissioned physical identity differs")
        if kind != "AWS::IAM::ManagedPolicy":
            role = clients("iam").get_role(RoleName=name)["Role"]
            if role["Arn"] != arn or not re.fullmatch(r"AROA[A-Z0-9]{17}", role["RoleId"]):
                raise ValueError("Commissioned role metadata differs")
            metadata[name] = {"arn": arn, "role_id": role["RoleId"]}
    return metadata


def verify_commissioning_update(desired, review, plan, clients):
    actual = commissioning_authorization(desired, review["account"], clients)
    role_ids = {arn: value["role_id"] for arn, value in actual["roles"].items()}
    if role_ids != plan["baseline_role_ids"]:
        raise ValueError("Commissioning role identities changed")
    apply_arn = (
        f"arn:aws:iam::{review['account']}:policy/ambient-release/ambient-release-apply-boundary"
    )
    versions = {arn: value["version"] for arn, value in actual["policies"].items()}
    if any(
        versions.get(arn) != version
        for arn, version in plan["baseline_policy_versions"].items()
        if arn != apply_arn
    ):
        raise ValueError("Unrelated commissioning policy version changed")
    return {
        arn.rsplit("/", 1)[-1]: {"arn": arn, "role_id": role_id}
        for arn, role_id in role_ids.items()
    }


def validate_commissioning_update_input(previous, desired, settings, review):
    from infrastructure.release_commissioning import validate_admin_template

    if review.get("use_previous_parameters") is not True:
        raise ValueError("Commissioning updates must preserve parameters")
    validate_admin_template(desired, settings)
    commissioning_identities(previous, review["account"])
    commissioning_identities(desired, review["account"])
    commissioning_delta(previous, desired)
    for key, value in (
        ("existing_template_sha256", previous),
        ("desired_template_sha256", desired),
    ):
        if review.get(key) != cf.digest(value):
            raise ValueError("Commissioning template fingerprint differs")


def verify_admin_result(kind, directory, review, plan, desired, clients, report):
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
    metadata, live_iam_verified = {}, False
    if kind == "commissioning":
        metadata = verify_commissioning_create(
            plan, commissioning_identities(desired, review["account"]), clients
        )
    elif kind == "boundary":
        verify_toolkit_authorization(directory, review, desired, clients, completed=True)
        live_iam_verified = True
    else:
        metadata = verify_commissioning_update(desired, review, plan, clients)
        live_iam_verified = True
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


def _load(directory, relative):
    import json

    return json.loads(cf.safe_file(directory, relative).read_text())
