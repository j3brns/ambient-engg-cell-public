"""Offline administrator-owned role stack and local SSO authority plan; never apply."""

import json
import re
from pathlib import Path

from infrastructure.release_permissions import build_permissions
from infrastructure.runtime_access import runtime_ceiling, runtime_trust

ACTIONS = ("prepare", "plan", "apply", "verify")
STACK_NAME = "ambient-release-commissioning"


def validate_settings(settings: dict) -> dict:
    if not isinstance(settings, dict) or set(settings) != {
        "permissions",
        "runtime",
        "repository",
        "repository_id",
        "authority_mode",
        "source_role_arn",
        "source_role_id",
    }:
        raise ValueError("Exact commissioning settings required")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", settings["repository"]):
        raise ValueError("Exact GitHub repository required")
    if type(settings["repository_id"]) is not int or settings["repository_id"] <= 0:
        raise ValueError("Numeric source repository identity required")
    validate_source_identity(settings)
    build_permissions(settings["permissions"])
    runtime_ceiling(runtime_config(settings))
    return settings


def validate_source_identity(settings: dict) -> None:
    account = settings["permissions"]["account"]
    if (
        settings["authority_mode"] != "local-sso"
        or not re.fullmatch(
            rf"arn:aws:iam::{account}:role/aws-reserved/sso\.amazonaws\.com/(?:us-[a-z]+-[0-9]/)?AWSReservedSSO_[A-Za-z0-9_+=,.@-]+_[0-9a-f]{{16}}",
            settings["source_role_arn"],
        )
        or not re.fullmatch(r"AROA[A-Z0-9]{17}", settings["source_role_id"])
    ):
        raise ValueError("Exact local SSO source role ARN and RoleId required")


def validate_source_role(settings: dict, role: dict) -> None:
    """Compare a read-only GetRole result before using the local authority."""
    validate_settings(settings)
    if (
        role.get("Arn") != settings["source_role_arn"]
        or role.get("RoleId") != settings["source_role_id"]
    ):
        raise ValueError("Local SSO source role was replaced or differs from the reviewed identity")


def runtime_config(settings: dict) -> dict:
    runtime = settings["runtime"]
    if not isinstance(runtime, dict) or set(runtime) != {
        "model_id",
        "guardrail_id",
        "guardrail_version",
        "signal_bucket",
        "code_bucket_key_enabled",
    }:
        raise ValueError("Exact administrator runtime settings required")
    return {
        **runtime,
        **{
            key: settings["permissions"][key]
            for key in ("account", "region", "runtime_name", "bucket", "code_kms_key_arn")
        },
    }


def role_arn(account: str, action: str) -> str:
    return f"arn:aws:iam::{account}:role/ambient-release/ambient-release-{action}"


def trust(settings: dict, action: str) -> dict:
    if action not in ACTIONS:
        raise ValueError("Unknown release action")
    validate_source_identity(settings)
    return {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Principal": {"AWS": settings["source_role_arn"]},
                "Action": "sts:AssumeRole",
            }
        ],
    }


def authority_plan(settings: dict, operational_config: dict) -> dict:
    from scripts.release_packet import validate_config

    validate_settings(settings)
    config = validate_config(operational_config)
    account = settings["permissions"]["account"]
    if config["account"] != account or config["region"] != "us-east-1":
        raise ValueError("Operational configuration target mismatch")
    expected_roles = {
        "deploy_role_arn": f"arn:aws:iam::{account}:role/cdk-hnb659fds-deploy-role-{account}-us-east-1",
        "execution_role_arn": f"arn:aws:iam::{account}:role/cdk-hnb659fds-cfn-exec-role-{account}-us-east-1",
    }
    if any(config[key] != value for key, value in expected_roles.items()):
        raise ValueError("Operational configuration must preserve existing CDK role bindings")
    for key in ("runtime_name", "application_boundary_arn"):
        if config[key] != settings["permissions"][key]:
            raise ValueError("Operational configuration scope mismatch")
    return {
        "schema": 1,
        "authority_mode": "local-sso",
        "source_role_arn": settings["source_role_arn"],
        "source_role_id": settings["source_role_id"],
        "action_roles": {action: role_arn(account, action) for action in ACTIONS},
        "requires_fresh_source_identity_check": True,
        "requires_explicit_packet_and_plan_approvals": True,
        "github_enabled": False,
        "gitlab_enabled": False,
        "requests": [],
        "notes": [
            "Use a local SSO session for the exact reviewed source role; never store session credentials in artifacts.",
            "Read the source IAM role and reject a changed ARN or RoleId before assuming a bounded action role.",
            "Local role assumption does not approve a packet, plan, administrator change or deployment.",
            "No GitHub federation or repository environment changes are proposed.",
        ],
    }


def validate_admin_template(template: dict, settings: dict) -> None:
    """Reject commissioning templates that differ from the source-owned IAM model."""
    validate_settings(settings)
    if not isinstance(template, dict) or set(template) != {"Resources"}:
        raise ValueError("Commissioning template must contain only reviewed resources")
    resources = template["Resources"]
    if not isinstance(resources, dict) or len(resources) != 11:
        raise ValueError("Commissioning template must contain exactly eleven resources")
    expected_logicals = set()
    profiles = build_permissions(settings["permissions"])
    for action, document in profiles.items():
        expected_logicals.update(_validate_action_identity(resources, settings, action, document))
    expected_logicals.update(_validate_runtime_identities(resources, settings))
    if set(resources) != expected_logicals:
        raise ValueError("Commissioning template contains an unreviewed resource")


def _find_identity(resources: dict, kind: str, field: str, name: str):
    matches = [
        (logical, value)
        for logical, value in resources.items()
        if value.get("Type") == kind and value.get("Properties", {}).get(field) == name
    ]
    if len(matches) != 1:
        raise ValueError("Commissioning identity is absent or duplicated")
    return matches[0]


def _validate_policy(properties: dict, name: str, path: str, document: dict) -> None:
    from scripts.release_authorization import normalized

    if set(properties) != {"Description", "ManagedPolicyName", "Path", "PolicyDocument"} or (
        properties["Description"] != ""
        or properties["ManagedPolicyName"] != name
        or properties["Path"] != path
        or normalized(properties["PolicyDocument"]) != normalized(document)
    ):
        raise ValueError("Commissioning managed policy differs from source")


def _validate_action_identity(resources, settings, action, document) -> set[str]:
    from scripts.release_authorization import normalized

    role_name = f"ambient-release-{action}"
    policy_name = role_name + "-boundary"
    role_id, role = _find_identity(resources, "AWS::IAM::Role", "RoleName", role_name)
    policy_id, policy = _find_identity(
        resources, "AWS::IAM::ManagedPolicy", "ManagedPolicyName", policy_name
    )
    expected = {
        "AssumeRolePolicyDocument": trust(settings, action),
        "ManagedPolicyArns": [{"Ref": policy_id}],
        "MaxSessionDuration": 3600,
        "Path": "/ambient-release/",
        "PermissionsBoundary": {"Ref": policy_id},
        "RoleName": role_name,
    }
    if set(role.get("Properties", {})) != set(expected) or normalized(
        role["Properties"]
    ) != normalized(expected):
        raise ValueError("Commissioning action role differs from source")
    _validate_policy(policy.get("Properties", {}), policy_name, "/ambient-release/", document)
    return {role_id, policy_id}


def _validate_runtime_identities(resources, settings) -> set[str]:
    from scripts.release_authorization import normalized

    runtime = runtime_config(settings)
    role_name = runtime["runtime_name"] + "-execution"
    policy_name = runtime["runtime_name"] + "-boundary"
    role_id, role = _find_identity(resources, "AWS::IAM::Role", "RoleName", role_name)
    policy_id, policy = _find_identity(
        resources, "AWS::IAM::ManagedPolicy", "ManagedPolicyName", policy_name
    )
    service_roles = [
        (logical, value)
        for logical, value in resources.items()
        if value.get("Type") == "AWS::IAM::ServiceLinkedRole"
    ]
    if len(service_roles) != 1:
        raise ValueError("Runtime identity service role is absent or duplicated")
    service_id, service = service_roles[0]
    expected = {
        "AssumeRolePolicyDocument": runtime_trust(runtime),
        "ManagedPolicyArns": [{"Ref": policy_id}],
        "Path": "/ambient-agent-runtime/",
        "PermissionsBoundary": {"Ref": policy_id},
        "RoleName": role_name,
    }
    if set(role.get("Properties", {})) != set(expected) or normalized(
        role["Properties"]
    ) != normalized(expected):
        raise ValueError("Fixed runtime role differs from source")
    _validate_policy(
        policy.get("Properties", {}),
        policy_name,
        "/ambient-agent-runtime/",
        runtime_ceiling(runtime),
    )
    retained = {"DeletionPolicy": "Retain", "UpdateReplacePolicy": "Retain"}
    if any(role.get(key) != value for key, value in retained.items()) or any(
        policy.get(key) != value for key, value in retained.items()
    ):
        raise ValueError("Fixed runtime IAM must retain on deletion and replacement")
    if service.get("Properties") != {
        "AWSServiceName": "runtime-identity.bedrock-agentcore.amazonaws.com"
    } or any(service.get(key) != value for key, value in retained.items()):
        raise ValueError("Runtime identity service role differs from source")
    return {role_id, policy_id, service_id}


def add_runtime_identities(stack, settings: dict) -> None:
    from aws_cdk import RemovalPolicy
    from aws_cdk import aws_iam as iam
    from cdk_nag import NagSuppressions

    config = runtime_config(settings)
    document = runtime_ceiling(config)
    policy = iam.ManagedPolicy(
        stack,
        "RuntimeBoundary",
        managed_policy_name=f"{config['runtime_name']}-boundary",
        path="/ambient-agent-runtime/",
        document=iam.PolicyDocument.from_json(document),
    )
    assumed = runtime_trust(config)["Statement"][0]
    role = iam.Role(
        stack,
        "RuntimeRole",
        role_name=f"{config['runtime_name']}-execution",
        path="/ambient-agent-runtime/",
        assumed_by=iam.ServicePrincipal(
            assumed["Principal"]["Service"], conditions=assumed["Condition"]
        ),
        permissions_boundary=policy,
        managed_policies=[policy],
    )
    service_role = iam.CfnServiceLinkedRole(
        stack,
        "RuntimeIdentityServiceRole",
        aws_service_name="runtime-identity.bedrock-agentcore.amazonaws.com",
    )
    for resource in (role, policy, service_role):
        resource.apply_removal_policy(RemovalPolicy.RETAIN)
    role.node.default_child.override_logical_id("RuntimeRole")
    policy.node.default_child.override_logical_id("RuntimeBoundary")
    patterns = sorted(
        {
            value
            for statement in document["Statement"]
            for value in (
                statement["Resource"]
                if isinstance(statement["Resource"], list)
                else [statement["Resource"]]
            )
            if "*" in value
        }
    )
    NagSuppressions.add_resource_suppressions(
        [role, policy],
        [
            {
                "id": "AwsSolutions-IAM5",
                "reason": "Administrator-owned stable ceiling permits only versioned operational-runtime ZIP reads, selected signal reads, runtime-prefixed logs and region/namespace restricted discovery and metrics. No routine release changes this policy.",
                "appliesTo": ["Resource::" + value for value in patterns],
            }
        ],
        apply_to_children=True,
    )


def synthesize(settings: dict, output: Path) -> dict:
    from aws_cdk import App, Aspects, CliCredentialsStackSynthesizer, Duration, Environment, Stack
    from aws_cdk import aws_iam as iam
    from cdk_nag import AwsSolutionsChecks, NagSuppressions

    from infrastructure.agent_runtime_stack import runtime_synthesis_metadata

    validate_settings(settings)
    if output.exists():
        raise ValueError("Use a fresh commissioning assembly directory")
    profiles = build_permissions(settings["permissions"])
    account = settings["permissions"]["account"]
    app = App(outdir=str(output))
    stack = Stack(
        app,
        STACK_NAME,
        env=Environment(account=account, region="us-east-1"),
        synthesizer=CliCredentialsStackSynthesizer(),
    )
    Aspects.of(app).add(AwsSolutionsChecks())
    for action, document in profiles.items():
        identifier = action.title()
        policy = iam.ManagedPolicy(
            stack,
            identifier + "Boundary",
            managed_policy_name=f"ambient-release-{action}-boundary",
            path="/ambient-release/",
            document=iam.PolicyDocument.from_json(document),
        )
        assumed = trust(settings, action)["Statement"][0]
        role = iam.Role(
            stack,
            identifier + "Role",
            role_name=f"ambient-release-{action}",
            path="/ambient-release/",
            max_session_duration=Duration.hours(1),
            assumed_by=iam.ArnPrincipal(assumed["Principal"]["AWS"]),
            permissions_boundary=policy,
            managed_policies=[policy],
        )
        resources = sorted(
            {
                r
                for statement in document["Statement"]
                for r in (
                    [statement["Resource"]]
                    if isinstance(statement["Resource"], str)
                    else statement["Resource"]
                )
                if "*" in r or "?" in r
            }
        )
        NagSuppressions.add_resource_suppressions(
            [policy, role],
            [
                {
                    "id": "AwsSolutions-IAM5",
                    "reason": "Reviewed release metadata namespaces and future stack/runtime IDs require resource patterns. Only identity probes, mapping enumeration and runtime creation use Resource:*. Exact conditions and counterexample tests live in release_permissions; runtime/application IAM administration is explicitly reviewed.",
                    "appliesTo": ["Resource::" + resource for resource in resources],
                }
            ],
            apply_to_children=True,
        )
    add_runtime_identities(stack, settings)
    app.synth()
    if any(
        entry["type"] in ("aws:cdk:error", "aws:cdk:warning")
        for _, entry in runtime_synthesis_metadata(output, stack.artifact_id)
    ):
        raise ValueError("Commissioning synthesis has unresolved diagnostics")
    template = json.loads((output / f"{STACK_NAME}.template.json").read_text())
    validate_admin_template(template, settings)
    return template
