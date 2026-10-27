"""Prepared IAM snapshots and narrowly resolved authorization changes."""

import copy
import json
import re
from urllib.parse import unquote


def pages(client, method, key, token="Marker", more="Marker", **arguments):
    seen = set()
    for _ in range(100):
        response = getattr(client, method)(**arguments)
        yield from response[key]
        marker = response.get(more)
        if not response.get("IsTruncated", bool(marker)):
            return
        if not marker or marker in seen:
            raise ValueError("Incomplete live verification pagination")
        seen.add(marker)
        arguments[token] = marker
    raise ValueError("Live verification pagination exceeded its bound")


def document(value):
    value = json.loads(unquote(value)) if isinstance(value, str) else value
    if isinstance(value, dict) and isinstance(value.get("Statement"), dict):
        value = {**value, "Statement": [value["Statement"]]}
    if not isinstance(value, dict) or not isinstance(value.get("Statement"), list):
        raise ValueError("Malformed live IAM document")
    return value


def normalized(value):
    if isinstance(value, dict):
        return {k: normalized(v) for k, v in value.items()}
    if isinstance(value, list):
        items = sorted((normalized(v) for v in value), key=lambda v: json.dumps(v, sort_keys=True))
        return items[0] if len(items) == 1 else items
    return value


def capture_authorization(clients, resources: list, account: str) -> dict:
    iam = clients("iam")
    result = {"schema": 1, "account": account, "roles": {}, "policies": {}}
    policies = {r["physical_id"] for r in resources if r["type"] == "AWS::IAM::ManagedPolicy"}
    for item in resources:
        if item["type"] not in {"AWS::IAM::Role", "AWS::IAM::ServiceLinkedRole"}:
            continue
        name = item["physical_id"]
        role = iam.get_role(RoleName=name)["Role"]
        attached = sorted(
            p["PolicyArn"]
            for p in pages(iam, "list_attached_role_policies", "AttachedPolicies", RoleName=name)
        )
        inline = {
            p: document(iam.get_role_policy(RoleName=name, PolicyName=p)["PolicyDocument"])
            for p in pages(iam, "list_role_policies", "PolicyNames", RoleName=name)
        }
        boundary = role.get("PermissionsBoundary", {}).get("PermissionsBoundaryArn")
        result["roles"][role["Arn"]] = {
            "role_id": role["RoleId"],
            "path": role["Path"],
            "trust": document(role["AssumeRolePolicyDocument"]),
            "boundary": boundary,
            "attached": attached,
            "inline": inline,
        }
        policies.update(attached)
        if boundary:
            policies.add(boundary)
    for arn in sorted(policies):
        meta = iam.get_policy(PolicyArn=arn)["Policy"]
        version = meta["DefaultVersionId"]
        result["policies"][arn] = {
            "version": version,
            "document": document(
                iam.get_policy_version(PolicyArn=arn, VersionId=version)["PolicyVersion"][
                    "Document"
                ]
            ),
        }
    validate_authorization(result, account)
    return result


def validate_authorization(value: dict, account: str) -> None:
    if (
        not isinstance(value, dict)
        or set(value) != {"schema", "account", "roles", "policies"}
        or value["schema"] != 1
        or value["account"] != account
        or not all(isinstance(value[k], dict) for k in ("roles", "policies"))
    ):
        raise ValueError("Malformed authorization snapshot")
    policy_pattern = rf"arn:aws:iam::(?:{account}|aws):policy/[A-Za-z0-9_+=,.@/-]+"
    for arn, role in value["roles"].items():
        if (
            not re.fullmatch(rf"arn:aws:iam::{account}:role/[A-Za-z0-9_+=,.@/-]+", arn)
            or set(role) != {"role_id", "path", "trust", "boundary", "attached", "inline"}
            or not re.fullmatch(r"AROA[A-Z0-9]+", role["role_id"])
            or not isinstance(role["path"], str)
            or not isinstance(role["inline"], dict)
            or not isinstance(role["attached"], list)
        ):
            raise ValueError("Malformed role authorization snapshot")
        document(role["trust"])
        for policy in role["inline"].values():
            document(policy)
        for policy in role["attached"] + ([role["boundary"]] if role["boundary"] else []):
            if not re.fullmatch(policy_pattern, policy) or policy not in value["policies"]:
                raise ValueError("Unbound role managed policy")
    for arn, policy in value["policies"].items():
        if (
            not re.fullmatch(policy_pattern, arn)
            or set(policy) != {"version", "document"}
            or not re.fullmatch(r"v[1-9][0-9]*", policy["version"])
        ):
            raise ValueError("Malformed managed policy snapshot")
        document(policy["document"])


def intrinsic(value) -> bool:
    if isinstance(value, dict):
        return any(k == "Ref" or k.startswith("Fn::") or intrinsic(v) for k, v in value.items())
    return isinstance(value, list) and any(map(intrinsic, value))


def update_document(actual: dict, old: dict, new: dict) -> dict:
    """Preserve resolved existing grants; only literal approved statement edits are supported."""
    if old == new:
        return actual
    if not intrinsic(new):
        return document(new)
    if (
        set(old) != set(new)
        or any(old[k] != new[k] for k in old if k != "Statement")
        or len(old["Statement"]) != len(new["Statement"])
    ):
        raise ValueError("Unreviewed IAM document restructuring")
    result = copy.deepcopy(actual)
    for before, after in zip(old["Statement"], new["Statement"], strict=True):
        if before == after:
            continue
        signature = {k: normalized(before.get(k)) for k in ("Sid", "Effect", "Action")}
        matches = [
            i
            for i, s in enumerate(result["Statement"])
            if {k: normalized(s.get(k)) for k in signature} == signature
        ]
        if len(matches) != 1 or intrinsic(after):
            raise ValueError("Cannot bind changed IAM statement to a reviewed live grant")
        result["Statement"][matches[0]] = after
    return result


def apply_authorization_delta(
    expected: dict, old: dict, new: dict, resources: list, allowed_roles=()
) -> None:
    physical = {r["logical_id"]: r["physical_id"] for r in resources}
    for logical, item in new["Resources"].items():
        if not item["Type"].startswith("AWS::IAM::") or item == old["Resources"].get(logical):
            continue
        previous = old["Resources"][logical]
        before, after = previous["Properties"], item["Properties"]
        if item["Type"] == "AWS::IAM::ManagedPolicy":
            raise ValueError("Routine releases cannot change managed permission ceilings")
        elif item["Type"] == "AWS::IAM::Role":
            if physical[logical] not in allowed_roles:
                raise ValueError("IAM change is outside the exact application callers")
            update_embedded_role(expected, physical[logical], before, after)
        elif item["Type"] == "AWS::IAM::Policy":
            if before["Roles"] != after["Roles"] or before["PolicyName"] != after["PolicyName"]:
                raise ValueError("Unreviewed policy attachment change")
            for target in after["Roles"]:
                role_name = physical[target["Ref"]]
                if role_name not in allowed_roles:
                    raise ValueError("IAM policy change is outside the exact application callers")
                role = next(
                    v for arn, v in expected["roles"].items() if arn.rsplit("/", 1)[-1] == role_name
                )
                name = after["PolicyName"]
                role["inline"][name] = update_document(
                    role["inline"][name], before["PolicyDocument"], after["PolicyDocument"]
                )
        else:
            raise ValueError("Unreviewed IAM resource change")


def compare_authorization(actual: dict, expected: dict) -> None:
    if normalized(actual["roles"]) != normalized(expected["roles"]) or set(
        actual["policies"]
    ) != set(expected["policies"]):
        raise ValueError("Live role authorization differs from the approved release")
    for arn, policy in expected["policies"].items():
        current = actual["policies"][arn]
        if (
            normalized(current["document"]) != normalized(policy["document"])
            or policy["version"] is not None
            and current["version"] != policy["version"]
        ):
            raise ValueError("Live managed policy differs from the approved release")


def update_embedded_role(expected, role_name, before, after):
    if {k: v for k, v in before.items() if k != "Policies"} != {
        k: v for k, v in after.items() if k != "Policies"
    }:
        raise ValueError("Unreviewed role identity or trust change")
    roles = [v for arn, v in expected["roles"].items() if arn.rsplit("/", 1)[-1] == role_name]
    if len(roles) != 1 or intrinsic(after.get("Policies", [])):
        raise ValueError("Unreviewed embedded role policy change")
    for policy in before.get("Policies", []):
        roles[0]["inline"].pop(policy["PolicyName"], None)
    roles[0]["inline"].update(
        {p["PolicyName"]: p["PolicyDocument"] for p in after.get("Policies", [])}
    )
