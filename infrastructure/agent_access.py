"""Explicit operational access to one AgentCore runtime from two platform callers."""

import json
import re

from .bootstrap_policies import MAX_POLICY_CHARACTERS, REGION, build_policies, role_path

CALLER_ROLES = {"chat_execution": "ChatExecutionRole", "job_execution": "TaskExecutionRole"}


def validate_agent_access(
    account: str, boundary_arn: str, runtime_arn: str | None, callers: dict[str, str] | None
) -> None:
    """Reject partial, foreign, wildcard or non-platform operational identities."""
    if runtime_arn is None and callers is None:
        return
    if not re.fullmatch(r"[0-9]{12}", account or "") or not re.fullmatch(
        rf"arn:aws:iam::{account}:policy/[A-Za-z0-9_+=,.@/-]+", boundary_arn or ""
    ):
        raise ValueError("Operational agent access requires an exact same-account boundary")
    if not isinstance(runtime_arn, str) or not re.fullmatch(
        rf"arn:aws:bedrock-agentcore:{REGION}:{account}:runtime/[A-Za-z][A-Za-z0-9_]{{0,47}}-[A-Za-z0-9]{{10}}",
        runtime_arn,
    ):
        raise ValueError("Agent runtime must be an exact same-account us-east-1 runtime ARN")
    if not isinstance(callers, dict) or set(callers) != set(CALLER_ROLES):
        raise ValueError("Exact chat_execution and job_execution caller role ARNs are required")
    prefix = (
        f"arn:aws:iam::{account}:role{role_path(boundary_arn)}amb-sandbox-MultiAgent-ambsandbox"
    )
    for name, suffix in CALLER_ROLES.items():
        arn = callers[name]
        if (
            not isinstance(arn, str)
            or not re.fullmatch(re.escape(prefix + suffix) + r"[A-Za-z0-9_-]+", arn)
            or len(arn.rsplit("/", 1)[-1]) > 64
        ):
            raise ValueError("Operational caller must identify the exact existing execution role")


def runtime_resources(runtime_arn: str) -> list[str]:
    return [runtime_arn, runtime_arn + "/runtime-endpoint/DEFAULT"]


def execution_denies(runtime_arn: str | None = None) -> list[dict]:
    if runtime_arn is None:
        return [{"Effect": "Deny", "Action": ["bedrock:*", "bedrock-agentcore:*"], "Resource": "*"}]
    return [
        {"Effect": "Deny", "Action": ["bedrock:*"], "Resource": "*"},
        {
            "Effect": "Deny",
            "Action": ["bedrock-agentcore:*"],
            "NotResource": runtime_resources(runtime_arn),
        },
    ]


def build_platform_policies(
    account: str,
    boundary_arn: str,
    agent_runtime_arn: str | None = None,
    agent_caller_role_arns: dict[str, str] | None = None,
) -> dict:
    """Leave the rehearsal packet unchanged unless exact operational inputs opt in."""
    validate_agent_access(account, boundary_arn, agent_runtime_arn, agent_caller_role_arns)
    policies = build_policies(account, boundary_arn)
    if agent_runtime_arn is None:
        return policies
    statements = policies["application_boundary"]["Statement"]
    denied = next(s for s in statements if s["Sid"] == "NoAdministrativeOrModelAuthority")
    denied["Action"] = ["iam:*", "sts:*", "bedrock:*"]
    callers = [agent_caller_role_arns[name] for name in CALLER_ROLES]
    resources = runtime_resources(agent_runtime_arn)
    statements.extend(
        [
            {
                "Sid": "OtherAgentCoreCallersDenied",
                "Effect": "Deny",
                "Action": ["bedrock-agentcore:*"],
                "Resource": "*",
                "Condition": {"ArnNotEquals": {"aws:PrincipalArn": callers}},
            },
            {
                "Sid": "OtherAgentCoreResourcesDenied",
                "Effect": "Deny",
                "Action": ["bedrock-agentcore:*"],
                "NotResource": resources,
            },
            {
                "Sid": "SelectedAgentRuntimeInvocation",
                "Effect": "Allow",
                "Action": ["bedrock-agentcore:InvokeAgentRuntime"],
                "Resource": resources,
                "Condition": {"ArnEquals": {"aws:PrincipalArn": callers}},
            },
        ]
    )
    if (
        len(json.dumps(policies["application_boundary"], separators=(",", ":")))
        > MAX_POLICY_CHARACTERS
    ):
        raise ValueError("Operational application boundary exceeds IAM managed-policy size")
    policies["review_notes"].append(
        "Operational exception: only the two exact existing platform caller ARNs may invoke the "
        "selected runtime/default endpoint. Platform direct model, IAM and STS authority remains "
        "denied. Verify caller physical ARNs against the live roles before an approved UPDATE."
    )
    return policies


def validate_review_access(review: dict, runtime: str | None, callers: dict | None) -> None:
    expected = (
        {"agent_runtime_arn": runtime, "agent_caller_role_arns": callers}
        if runtime is not None
        else None
    )
    if review.get("operational_access") != expected:
        raise ValueError("Operational policy inputs differ from the sealed application")
