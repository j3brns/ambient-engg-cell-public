"""Offline GitHub OIDC role stack and environment request plan; never apply."""

import json
import re
from pathlib import Path

from infrastructure.release_permissions import build_permissions
from infrastructure.runtime_access import runtime_ceiling, runtime_trust

ACTIONS = ("prepare", "plan", "apply", "verify")
STAGES = ("runtime", "application")
STACK_NAME = "ambient-release-commissioning"


def validate_settings(settings: dict) -> dict:
    if not isinstance(settings, dict) or set(settings) != {
        "permissions",
        "runtime",
        "repository",
        "repository_id",
        "repository_owner_id",
        "reviewer_id",
    }:
        raise ValueError("Exact commissioning settings required")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", settings["repository"]):
        raise ValueError("Exact GitHub repository required")
    for key in ("repository_id", "repository_owner_id", "reviewer_id"):
        if type(settings[key]) is not int or settings[key] <= 0:
            raise ValueError("GitHub numeric identities required")
    build_permissions(settings["permissions"])
    runtime_ceiling(runtime_config(settings))
    return settings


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
    account = settings["permissions"]["account"]
    host = "token.actions.githubusercontent.com"
    owner, repository = settings["repository"].split("/")
    subject = (
        f"repo:{owner}@{settings['repository_owner_id']}/{repository}@{settings['repository_id']}"
    )
    return {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Principal": {"Federated": f"arn:aws:iam::{account}:oidc-provider/{host}"},
                "Action": "sts:AssumeRoleWithWebIdentity",
                "Condition": {
                    "StringEquals": {
                        host + ":aud": "sts.amazonaws.com",
                        host + ":sub": [
                            f"{subject}:environment:ambient-operational-{stage}-{action}"
                            for stage in STAGES
                        ],
                    }
                },
            }
        ],
    }


def environment_plan(settings: dict, operational_config: dict) -> dict:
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
    requests = []
    for stage in STAGES:
        for action in ACTIONS:
            name = f"ambient-operational-{stage}-{action}"
            endpoint = f"repos/{settings['repository']}/environments/{name}"
            body = {
                "wait_timer": 0,
                "prevent_self_review": False,
                "reviewers": (
                    [{"type": "User", "id": settings["reviewer_id"]}]
                    if action in ("plan", "apply")
                    else []
                ),
                "deployment_branch_policy": {
                    "protected_branches": False,
                    "custom_branch_policies": True,
                },
            }
            values = {
                "AWS_ACCOUNT_ID": account,
                f"OPERATIONAL_{'READ' if action == 'prepare' else action.upper()}_ROLE_ARN": role_arn(
                    account, action
                ),
            }
            if action == "prepare":
                values["OPERATIONAL_CONFIG_JSON"] = json.dumps(
                    config, sort_keys=True, separators=(",", ":")
                )
            requests.append(
                {
                    "environment": name,
                    "environment_request": {"method": "PUT", "endpoint": endpoint, "body": body},
                    "branch_request": {
                        "method": "POST",
                        "endpoint": endpoint + "/deployment-branch-policies",
                        "body": {"name": "main", "type": "branch"},
                    },
                    "variables": values,
                    "approval_variables_initially_unset": [
                        "OPERATIONAL_APPROVED_PACKET_SHA256",
                        "OPERATIONAL_APPROVED_PLAN_SHA256",
                    ],
                }
            )
    return {
        "schema": 1,
        "repository": settings["repository"],
        "repository_id": settings["repository_id"],
        "repository_owner_id": settings["repository_owner_id"],
        "immutable_subject": True,
        "github_only": True,
        "requests": requests,
        "notes": [
            "This plan makes no API calls; inspect existing environment settings before applying.",
            "Only branch main may deploy; a GitHub environment OIDC subject does not encode the branch.",
            "The owner may approve their own dispatch because they are the only configured reviewer.",
            "Never create or populate approval variables from workflow inputs or artifacts.",
            "Prevent administrator bypass in environment protection settings and read it back before role use.",
            "GitLab trust is excluded; existing environments, roles and provider configuration are preserved.",
        ],
    }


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
        inline_policies={"RuntimeAccess": iam.PolicyDocument.from_json(document)},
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
            assumed_by=iam.FederatedPrincipal(
                assumed["Principal"]["Federated"],
                conditions=assumed["Condition"],
                assume_role_action=assumed["Action"],
            ),
            permissions_boundary=policy,
            inline_policies={"OperationalRelease": iam.PolicyDocument.from_json(document)},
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
    if sorted(resource["Type"] for resource in template["Resources"].values()) != sorted(
        ["AWS::IAM::Role", "AWS::IAM::ManagedPolicy"] * 5 + ["AWS::IAM::ServiceLinkedRole"]
    ):
        raise ValueError(
            "Commissioning must contain exactly five roles, five boundaries and one service-linked role"
        )
    return template
