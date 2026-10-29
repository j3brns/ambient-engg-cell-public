"""Runtime settings bind the discovered S3 encryption key without provisioning it."""

import re


def runtime_output_arn(outputs: dict, account: str, region: str) -> str:
    """Validate CloudFormation's Ref (ID on current handler) against its runtime ID."""
    runtime_id = outputs.get("AgentRuntimeId")
    if runtime_id is None and isinstance(outputs.get("AgentRuntimeArn"), str):
        runtime_id = outputs["AgentRuntimeArn"].rsplit("/", 1)[-1]
    if not isinstance(runtime_id, str) or not re.fullmatch(
        r"[A-Za-z][A-Za-z0-9_]{0,47}-[A-Za-z0-9]{10}", runtime_id
    ):
        raise ValueError("Invalid runtime output identity")
    arn = f"arn:aws:bedrock-agentcore:{region}:{account}:runtime/{runtime_id}"
    if outputs.get("AgentRuntimeArn") not in (runtime_id, arn):
        raise ValueError("Runtime ARN output differs from runtime ID")
    return arn


def validate_encryption(value: dict, account: str, region: str) -> None:
    if (
        not isinstance(value, dict)
        or set(value) != {"algorithm", "key_arn", "key_manager", "bucket_key_enabled"}
        or type(value["bucket_key_enabled"]) is not bool
    ):
        raise ValueError("Invalid runtime code encryption snapshot")
    if value["algorithm"] == "AES256":
        if (
            value["key_arn"] is not None
            or value["key_manager"] is not None
            or value["bucket_key_enabled"]
        ):
            raise ValueError("Invalid S3-managed encryption settings")
    elif value["algorithm"] == "aws:kms":
        if (
            value["key_manager"] != "AWS"
            or not isinstance(value["key_arn"], str)
            or not re.fullmatch(
                rf"arn:aws:kms:{region}:{account}:key/[0-9a-f]{{8}}-(?:[0-9a-f]{{4}}-){{3}}[0-9a-f]{{12}}",
                value["key_arn"],
            )
        ):
            raise ValueError("Runtime code requires the exact regional AWS-managed S3 key")
    else:
        raise ValueError("Unsupported runtime code encryption")


def discover_encryption(bucket: str, config: dict, clients) -> dict:
    rules = clients("s3").get_bucket_encryption(
        Bucket=bucket, ExpectedBucketOwner=config["account"]
    )["ServerSideEncryptionConfiguration"]["Rules"]
    if len(rules) != 1:
        raise ValueError("Expected one bootstrap bucket encryption rule")
    rule = rules[0]
    default = rule["ApplyServerSideEncryptionByDefault"]
    result = {
        "algorithm": default["SSEAlgorithm"],
        "key_arn": None,
        "key_manager": None,
        "bucket_key_enabled": rule.get("BucketKeyEnabled", False),
    }
    if result["algorithm"] == "aws:kms":
        metadata = clients("kms").describe_key(KeyId="alias/aws/s3")["KeyMetadata"]
        if (
            metadata.get("KeyState") != "Enabled"
            or metadata.get("KeyUsage") != "ENCRYPT_DECRYPT"
            or default.get("KMSMasterKeyID")
            not in (None, "alias/aws/s3", metadata["Arn"], metadata["KeyId"])
        ):
            raise ValueError("Bootstrap encryption does not use the enabled AWS-managed S3 key")
        result.update(key_arn=metadata["Arn"], key_manager=metadata["KeyManager"])
    validate_encryption(result, config["account"], config["region"])
    return result


def runtime_settings(config: dict, runtime: dict) -> dict:
    encryption = runtime["code_encryption"]
    validate_encryption(encryption, config["account"], config["region"])
    return {
        "account": config["account"],
        "region": config["region"],
        "runtime_name": config["runtime_name"],
        "model_id": config["model_id"],
        "model_resource_arns": [
            f"arn:aws:bedrock:us-east-1::foundation-model/{config['model_id']}"
        ],
        "guardrail_id": config["guardrail_id"],
        "guardrail_version": config["guardrail_version"],
        "signal_bucket": runtime["signal_bucket"],
        "code_kms_key_arn": encryption["key_arn"],
        "code_bucket_key_enabled": encryption["bucket_key_enabled"],
    }


def verify_object_encryption(head: dict, expected: dict) -> None:
    if (
        head.get("ServerSideEncryption") != expected["algorithm"]
        or head.get("SSEKMSKeyId") != expected["key_arn"]
        or head.get("BucketKeyEnabled", False) != expected["bucket_key_enabled"]
    ):
        raise ValueError("Runtime code object encryption differs from reviewed settings")


ADMIN_STACK = "ambient-release-commissioning"
SLR_NAME = "AWSServiceRoleForBedrockAgentCoreRuntimeIdentity"
SLR_SERVICE = "runtime-identity.bedrock-agentcore.amazonaws.com"
SLR_POLICY = (
    "arn:aws:iam::aws:policy/aws-service-role/BedrockAgentCoreRuntimeIdentityServiceRolePolicy"
)


def ceiling_config(config: dict, runtime: dict) -> dict:
    return {
        **{
            key: config[key]
            for key in (
                "account",
                "region",
                "runtime_name",
                "model_id",
                "guardrail_id",
                "guardrail_version",
            )
        },
        "bucket": runtime["code_bucket"],
        "signal_bucket": runtime["signal_bucket"],
        "code_kms_key_arn": runtime["code_encryption"]["key_arn"],
        "code_bucket_key_enabled": runtime["code_encryption"]["bucket_key_enabled"],
    }


def check_admin_snapshot(directory, packet: dict) -> None:
    import json

    from infrastructure.runtime_access import (
        runtime_boundary_arn,
        runtime_ceiling,
        runtime_role_arn,
        runtime_trust,
    )
    from scripts.release_authorization import normalized, validate_authorization
    from scripts.release_packet import artifact

    snapshot = packet["snapshots"][ADMIN_STACK]
    config = ceiling_config(packet["config"], packet["runtime"])
    role_arn = runtime_role_arn(config["account"], config["runtime_name"])
    boundary = runtime_boundary_arn(config["account"], config["runtime_name"])
    expected = runtime_ceiling(config)
    template = json.loads(artifact(directory, snapshot["template"]).read_text())
    auth = json.loads(artifact(directory, snapshot["authorization"]).read_text())
    validate_authorization(auth, config["account"])
    check_admin_inventory(template, snapshot, role_arn, boundary)
    if snapshot["role_ids"] != {arn: value["role_id"] for arn, value in auth["roles"].items()}:
        raise ValueError("Admin role identity inventory is incomplete")
    role = auth["roles"].get(role_arn)
    if not role or (
        role["role_id"] != snapshot["role_ids"].get(role_arn)
        or role["path"] != "/ambient-agent-runtime/"
        or role["boundary"] != boundary
        or role["attached"] != [boundary]
        or role["inline"] != {}
        or normalized(role["trust"]) != normalized(runtime_trust(config))
        or normalized(auth["policies"][boundary]["document"]) != normalized(expected)
    ):
        raise ValueError("Admin runtime authorization differs from the frozen configuration")
    properties = template["Resources"]["RuntimeRole"]["Properties"]
    if (
        properties.get("RoleName") != role_arn.rsplit("/", 1)[-1]
        or properties.get("Path") != "/ambient-agent-runtime/"
        or properties.get("PermissionsBoundary") != {"Ref": "RuntimeBoundary"}
        or normalized(properties.get("AssumeRolePolicyDocument"))
        != normalized(runtime_trust(config))
        or properties.get("Policies", []) != []
        or properties.get("ManagedPolicyArns") != [{"Ref": "RuntimeBoundary"}]
        or normalized(template["Resources"]["RuntimeBoundary"]["Properties"]["PolicyDocument"])
        != normalized(expected)
    ):
        raise ValueError("Admin runtime template differs from the frozen configuration")
    check_identity_role(template, snapshot, auth, config["account"])
    check_ci_ceilings(template, snapshot, auth, config["account"])


def check_admin_inventory(template: dict, snapshot: dict, role: str, boundary: str) -> None:
    resources = template["Resources"]
    expected_types = (
        ["AWS::IAM::Role"] * 5 + ["AWS::IAM::ManagedPolicy"] * 5 + ["AWS::IAM::ServiceLinkedRole"]
    )
    if sorted(item["Type"] for item in resources.values()) != sorted(expected_types):
        raise ValueError("Admin commissioning must own all fixed IAM resources")
    inventory = {item["logical_id"]: item for item in snapshot["resources"]}
    if set(inventory) != set(resources) or any(
        inventory[key]["type"] != resources[key]["Type"] for key in resources
    ):
        raise ValueError("Admin physical inventory differs from the commissioned template")
    for logical, physical, kind in (
        ("RuntimeRole", role.rsplit("/", 1)[-1], "AWS::IAM::Role"),
        ("RuntimeBoundary", boundary, "AWS::IAM::ManagedPolicy"),
        ("RuntimeIdentityServiceRole", SLR_NAME, "AWS::IAM::ServiceLinkedRole"),
    ):
        item = resources.get(logical, {})
        if (
            item.get("Type") != kind
            or inventory[logical]["physical_id"] != physical
            or item.get("DeletionPolicy") != "Retain"
            or item.get("UpdateReplacePolicy") != "Retain"
        ):
            raise ValueError("Fixed admin IAM identity or retention differs")


def check_identity_role(template: dict, snapshot: dict, auth: dict, account: str) -> None:
    from scripts.release_authorization import normalized

    path = f"/aws-service-role/{SLR_SERVICE}/"
    arn = f"arn:aws:iam::{account}:role{path}{SLR_NAME}"
    role = auth["roles"].get(arn)
    trust = {
        "Version": "2012-10-17",
        "Statement": [
            {"Effect": "Allow", "Principal": {"Service": SLR_SERVICE}, "Action": "sts:AssumeRole"}
        ],
    }
    if not role or (
        role["role_id"] != snapshot["role_ids"].get(arn)
        or role["path"] != path
        or role["boundary"] is not None
        or role["attached"] != [SLR_POLICY]
        or role["inline"] != {}
        or normalized(role["trust"]) != normalized(trust)
        or template["Resources"]["RuntimeIdentityServiceRole"]["Properties"].get("AWSServiceName")
        != SLR_SERVICE
    ):
        raise ValueError("Admin runtime identity service role is absent or changed")


def check_runtime_ownership(template: dict, resources: list, config: dict) -> None:
    from infrastructure.runtime_access import runtime_role_arn

    expected_role = runtime_role_arn(config["account"], config["runtime_name"])
    owned = template["Resources"]
    if (
        set(owned) != {"Runtime"}
        or owned["Runtime"]["Type"] != "AWS::BedrockAgentCore::Runtime"
        or owned["Runtime"]["Properties"].get("RoleArn") != expected_role
        or len(resources) != 1
        or resources[0]["logical_id"] != "Runtime"
        or resources[0]["type"] != "AWS::BedrockAgentCore::Runtime"
    ):
        raise ValueError("Routine runtime stack must own only Runtime using the fixed admin role")


def admin_review(packet: dict, original: dict, desired: dict) -> dict:
    import hashlib

    from scripts.release_packet import canonical

    return {
        "schema": 1,
        "source_revision": packet["source_revision"],
        "account": packet["account"],
        "region": packet["region"],
        "stack_id": packet["snapshots"]["CDKToolkit"]["stack_id"],
        "admin_required": original != desired,
        "action": "admin_boundary_update",
        "existing_template_sha256": hashlib.sha256(canonical(original)).hexdigest(),
        "desired_template_sha256": hashlib.sha256(canonical(desired)).hexdigest(),
    }


def check_resource_identities(snapshot: dict) -> None:
    resources = snapshot["resources"]
    if not isinstance(resources, list) or any(
        not isinstance(r, dict)
        or set(r) != {"logical_id", "physical_id", "type"}
        or not all(isinstance(v, str) and v for v in r.values())
        for r in resources
    ):
        raise ValueError("Invalid resource identity inventory")
    if len({r["logical_id"] for r in resources}) != len(resources):
        raise ValueError("Duplicate resource identity")
    if not isinstance(snapshot["outputs"], dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in snapshot["outputs"].items()
    ):
        raise ValueError("Invalid stack outputs")


def commissioning_settings() -> dict:
    import json
    from pathlib import Path

    from infrastructure.release_commissioning import validate_settings

    path = Path(__file__).resolve().parents[1] / "config/operational-commissioning.json"
    return validate_settings(json.loads(path.read_text()))


def check_ci_ceilings(template: dict, snapshot: dict, authorization: dict, account: str) -> None:
    from infrastructure.release_commissioning import role_arn, trust
    from infrastructure.release_permissions import build_permissions
    from scripts.release_authorization import normalized

    settings = commissioning_settings()
    if settings["permissions"]["account"] != account:
        raise ValueError("Admin commissioning source account differs from release")
    policies = build_permissions(settings["permissions"])
    for action, expected in policies.items():
        role = role_arn(account, action)
        policy = f"arn:aws:iam::{account}:policy/ambient-release/ambient-release-{action}-boundary"
        current = authorization["roles"].get(role)
        if not current or (
            current["role_id"] != snapshot["role_ids"].get(role)
            or current["path"] != "/ambient-release/"
            or current["boundary"] != policy
            or current["attached"] != [policy]
            or current["inline"] != {}
            or normalized(current["trust"]) != normalized(trust(settings, action))
            or normalized(authorization["policies"][policy]["document"]) != normalized(expected)
        ):
            raise ValueError("Admin CI authorization differs from source-owned ceiling")
        check_ci_template(template, snapshot, role, policy, expected, trust(settings, action))


def check_ci_template(template, snapshot, role, policy, expected, trust):
    from scripts.release_authorization import normalized

    identities = {}
    for field, name, kind in (
        ("RoleName", role.rsplit("/", 1)[-1], "AWS::IAM::Role"),
        ("ManagedPolicyName", policy.rsplit("/", 1)[-1], "AWS::IAM::ManagedPolicy"),
    ):
        matches = [
            (logical, value["Properties"])
            for logical, value in template["Resources"].items()
            if value["Type"] == kind and value.get("Properties", {}).get(field) == name
        ]
        if len(matches) != 1:
            raise ValueError("Admin CI template identity is absent or duplicated")
        identities[field] = matches[0]
    role_id, role_props = identities["RoleName"]
    policy_id, policy_props = identities["ManagedPolicyName"]
    physical = {row["logical_id"]: row["physical_id"] for row in snapshot["resources"]}
    expected_role = {
        "RoleName": role.rsplit("/", 1)[-1],
        "Path": "/ambient-release/",
        "MaxSessionDuration": 3600,
        "AssumeRolePolicyDocument": trust,
        "PermissionsBoundary": {"Ref": policy_id},
        "ManagedPolicyArns": [{"Ref": policy_id}],
    }
    expected_policy = {
        "Description": "",
        "ManagedPolicyName": policy.rsplit("/", 1)[-1],
        "Path": "/ambient-release/",
        "PolicyDocument": expected,
    }
    if (
        physical.get(role_id) != role.rsplit("/", 1)[-1]
        or physical.get(policy_id) != policy
        or normalized(role_props) != normalized(expected_role)
        or normalized(policy_props) != normalized(expected_policy)
    ):
        raise ValueError("Admin CI template differs from source-owned ceiling")


def authority_binding() -> dict:
    settings = commissioning_settings()
    if settings.get("authority_mode") != "local-sso":
        raise ValueError("Operational releases require source-bound local SSO authority")
    return {key: settings[key] for key in ("authority_mode", "source_role_arn", "source_role_id")}
