"""Seal a reviewed operational assembly offline; never approve or apply AWS changes."""

import argparse
import fnmatch
import hashlib
import json
import re
from pathlib import Path

from infrastructure.agent_access import execution_denies, runtime_resources, validate_agent_access
from infrastructure.bootstrap_policies import role_path
from scripts.sandbox_assembly import (
    CDK_VERSION,
    REGION,
    STACKS,
    function_id,
    inventory,
    references,
    validate_assets,
    validate_delegated_roles,
)


def items(value: object) -> list:
    return value if isinstance(value, list) else [value]


def role_for_function(resources: dict, logical: str) -> str:
    value = resources[logical]["Properties"].get("Role")
    reference = value.get("Fn::GetAtt") if isinstance(value, dict) else None
    if (
        not isinstance(reference, list)
        or len(reference) != 2
        or reference[1] != "Arn"
        or resources.get(reference[0], {}).get("Type") != "AWS::IAM::Role"
    ):
        raise ValueError("Function must reference its assembly-owned execution role")
    return reference[0]


def operational_functions(resources: dict) -> dict[str, str]:
    return {
        "chat_execution": function_id(
            resources, f"{STACKS[0]}-chat-execution", "ambient_cell.platform.chat_execution.handler"
        ),
        "job_execution": function_id(
            resources, f"{STACKS[0]}-job-execution", "ambient_cell.platform.job_execution.handler"
        ),
    }


def validate_triggers(resources: dict, functions: dict[str, str]) -> None:
    worker = functions["job_execution"]
    queues = [
        key
        for key, resource in resources.items()
        if resource["Type"] == "AWS::SQS::Queue"
        and resource.get("Properties", {}).get("QueueName") == f"{STACKS[0]}-job-execution-queue"
    ]
    mappings = [
        r["Properties"]
        for r in resources.values()
        if r["Type"] == "AWS::Lambda::EventSourceMapping"
    ]
    if len(queues) != 1 or len(mappings) != 1:
        raise ValueError("Expected one operational worker queue and mapping")
    mapping = mappings[0]
    maximum = mapping.get("ScalingConfig", {}).get("MaximumConcurrency")
    if (
        mapping.get("Enabled", True) is not True
        or type(maximum) is not int
        or maximum != 2
        or not references(mapping.get("FunctionName"), worker)
        or not references(mapping.get("EventSourceArn"), queues[0])
    ):
        raise ValueError("Operational mapping must enable the worker queue with concurrency two")
    scheduler = function_id(
        resources, f"{STACKS[0]}-scheduler", "ambient_cell.platform.scheduler.handler"
    )
    rules = [
        r["Properties"]
        for r in resources.values()
        if r["Type"] == "AWS::Events::Rule" and "ScheduleExpression" in r.get("Properties", {})
    ]
    if len(rules) != 1 or rules[0].get("State") != "ENABLED":
        raise ValueError("Expected one enabled operational scheduler")
    targets = rules[0].get("Targets", [])
    if len(targets) != 1 or not references(targets[0].get("Arn"), scheduler):
        raise ValueError("Operational scheduler must target only the scheduler function")


def validate_capacity_and_tracing(resources: dict) -> None:
    for resource in resources.values():
        props = resource.get("Properties", {})
        if "ProvisionedConcurrencyConfig" in props or resource["Type"] in {
            "AWS::ApplicationAutoScaling::ScalableTarget",
            "AWS::CloudFormation::Stack",
        }:
            raise ValueError("Provisioned scaling and nested stacks are outside this review")
        if resource["Type"] == "AWS::Lambda::Function" and "ReservedConcurrentExecutions" in props:
            raise ValueError("Operational functions must use the unreserved concurrency pool")
        if (
            resource["Type"] == "AWS::ApiGateway::Stage"
            and props.get("TracingEnabled") is not False
        ):
            raise ValueError("Operational rehearsal must keep API tracing explicitly disabled")


def inline_statements(resource: dict) -> list[dict]:
    return [
        statement
        for policy in resource.get("Properties", {}).get("Policies", [])
        for statement in policy["PolicyDocument"]["Statement"]
    ]


def agentcore_allow(statement: dict) -> bool:
    if statement.get("Effect") != "Allow":
        return False
    if "NotAction" in statement:
        raise ValueError("Allow with NotAction requires separate policy review")
    return any(
        action.lower().startswith("bedrock-agentcore:")
        or fnmatch.fnmatchcase("bedrock-agentcore:invokeagentruntime", action.lower())
        for action in items(statement.get("Action", []))
    )


def validate_invocations(
    resources: dict, selected: dict[str, str], runtime: str, callers: dict
) -> None:
    statements = {logical: inline_statements(resources[logical]) for logical in selected}
    for resource in resources.values():
        if resource["Type"] not in {"AWS::IAM::Policy", "AWS::IAM::ManagedPolicy"}:
            continue
        props = resource["Properties"]
        grants = [s for s in props["PolicyDocument"]["Statement"] if agentcore_allow(s)]
        if not grants:
            continue
        targets = props.get("Roles", [])
        matched = [logical for logical in selected if {"Ref": logical} in targets]
        if len(targets) != 1 or len(matched) != 1:
            raise ValueError("AgentCore policy must attach only to one selected execution role")
        statements[matched[0]].extend(grants)
    for logical, kind in selected.items():
        grants = [s for s in statements[logical] if agentcore_allow(s)]
        if len(grants) != 1:
            raise ValueError("Each operational caller needs exactly one AgentCore invocation grant")
        grant = grants[0]
        if (
            items(grant.get("Action")) != ["bedrock-agentcore:InvokeAgentRuntime"]
            or set(items(grant.get("Resource"))) != set(runtime_resources(runtime))
            or "NotResource" in grant
            or grant.get("Condition") != {"ArnEquals": {"aws:PrincipalArn": callers[kind]}}
        ):
            raise ValueError(
                "AgentCore allow must match the exact caller, runtime and DEFAULT endpoint"
            )


def validate_roles(resources: dict, boundary: str, selected: dict[str, str], runtime: str) -> None:
    roles = {key: r for key, r in resources.items() if r["Type"] == "AWS::IAM::Role"}
    if not roles:
        raise ValueError("Empty application role inventory")
    for logical, resource in roles.items():
        props = resource["Properties"]
        if props.get("PermissionsBoundary") != boundary or props.get("Path") != role_path(boundary):
            raise ValueError("Role must retain its exact boundary and namespace")
        statements = inline_statements(resource)
        if any(
            s not in statements for s in execution_denies(runtime if logical in selected else None)
        ):
            raise ValueError("Role execution deny is missing or changed")
        if logical not in selected and any(agentcore_allow(s) for s in statements):
            raise ValueError("AgentCore allow is outside the two selected callers")


def validate_platform(resources: dict, boundary: str, runtime: str, callers: dict) -> None:
    functions = operational_functions(resources)
    selected = {role_for_function(resources, logical): kind for kind, logical in functions.items()}
    if len(selected) != 2:
        raise ValueError("Chat and job execution must use distinct roles")
    helpers = {}
    for logical, resource in resources.items():
        if resource["Type"] != "AWS::Lambda::Function":
            continue
        role = role_for_function(resources, logical)
        if role in selected and logical != functions[selected[role]]:
            raise ValueError("Another function shares an operational invocation role")
        kind = next(
            (
                kind
                for kind in ("CustomS3AutoDeleteObjects", "CustomCDKBucketDeployment")
                if logical.startswith(kind)
            ),
            None,
        )
        if kind:
            if kind in helpers:
                raise ValueError("Duplicate helper provider requires separate review")
            helpers[kind] = role
            if {"Effect": "Deny", "Action": ["logs:CreateLogGroup"], "Resource": "*"} not in (
                inline_statements(resources[role])
            ):
                raise ValueError("Helper log-group creation deny is missing")
    if len(helpers) != 2 or len(set(helpers.values())) != 2:
        raise ValueError("Expected the two reviewed helper execution roles")
    validate_roles(resources, boundary, selected, runtime)
    validate_invocations(resources, selected, runtime, callers)
    validate_triggers(resources, functions)


def build_review(
    directory: Path,
    revision: str,
    account: str,
    boundary: str,
    runtime: str,
    callers: dict[str, str],
    delegated_roles: dict[str, str],
) -> dict:
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Exact source revision required")
    if runtime is None or callers is None:
        raise ValueError("Operational runtime and caller inputs are required")
    validate_agent_access(account, boundary, runtime, callers)
    for arn in delegated_roles.values():
        if not re.fullmatch(rf"arn:aws:iam::{account}:role/[A-Za-z0-9_+=,.@/-]+", arn):
            raise ValueError("Exact same-account delegated roles are required")
    files = inventory(directory)
    manifest = json.loads((directory / "manifest.json").read_text())
    validate_assets(directory, manifest["artifacts"], account)
    validate_delegated_roles(directory, delegated_roles)
    stacks = {
        k: v for k, v in manifest["artifacts"].items() if v["type"] == "aws:cloudformation:stack"
    }
    if set(stacks) != set(STACKS):
        raise ValueError("Expected exactly the existing two application stacks")
    for name, artifact in stacks.items():
        if artifact["environment"] != f"aws://{account}/{REGION}":
            raise ValueError("Assembly target mismatch")
        filename = artifact["properties"]["templateFile"]
        if Path(filename).name != filename:
            raise ValueError("Template path must remain inside the assembly")
        resources = json.loads((directory / filename).read_text())["Resources"]
        validate_capacity_and_tracing(resources)
        if name == STACKS[1]:
            validate_platform(resources, boundary, runtime, callers)
        else:
            validate_roles(resources, boundary, {}, runtime)
            validate_invocations(resources, {}, runtime, callers)
    review = {
        "source_revision": revision,
        "account": account,
        "region": REGION,
        "cdk_version": CDK_VERSION,
        "files": files,
        "operational_access": {"agent_runtime_arn": runtime, "agent_caller_role_arns": callers},
        "ready_to_apply": False,
        "required_live_review": [
            "Verify exact caller role ARNs against existing Lambda roles and immutable stack IDs",
            "Inspect enabled schedules, signals and queued work before activating triggers",
            "Review UPDATE change sets and reject unintended replacements or deletions",
        ],
    }
    return review


def seal_operational(
    directory: Path,
    revision: str,
    account: str,
    boundary: str,
    runtime: str,
    callers: dict[str, str],
    delegated_roles: dict[str, str],
) -> str:
    review = build_review(directory, revision, account, boundary, runtime, callers, delegated_roles)
    encoded = json.dumps(review, sort_keys=True, separators=(",", ":")).encode()
    (directory / "review.json").write_bytes(encoded)
    return hashlib.sha256(encoded).hexdigest()


def verify_operational(
    directory: Path,
    revision: str,
    account: str,
    boundary: str,
    runtime: str,
    callers: dict[str, str],
    delegated_roles: dict[str, str],
    approved: str,
) -> str:
    if not re.fullmatch(r"[0-9a-f]{64}", approved):
        raise ValueError("Exact approved operational digest required")
    encoded = (directory / "review.json").read_bytes()
    if hashlib.sha256(encoded).hexdigest() != approved:
        raise ValueError("Operational approval digest mismatch")
    expected = build_review(
        directory, revision, account, boundary, runtime, callers, delegated_roles
    )
    if json.loads(encoded) != expected:
        raise ValueError("Operational assembly or inputs changed after review")
    return approved


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assembly", type=Path, required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--account", required=True)
    parser.add_argument("--boundary-arn", required=True)
    parser.add_argument("--runtime-arn", required=True)
    parser.add_argument("--chat-role-arn", required=True)
    parser.add_argument("--job-role-arn", required=True)
    parser.add_argument("--deploy-role-arn", required=True)
    parser.add_argument("--execution-role-arn", required=True)
    parser.add_argument(
        "--approved-sha256", help="Verify an existing approved seal without rewriting it"
    )
    args = parser.parse_args()
    try:
        inputs = {
            "directory": args.assembly,
            "revision": args.revision,
            "account": args.account,
            "boundary": args.boundary_arn,
            "runtime": args.runtime_arn,
            "callers": {"chat_execution": args.chat_role_arn, "job_execution": args.job_role_arn},
            "delegated_roles": {
                "assumeRoleArn": args.deploy_role_arn,
                "cloudFormationExecutionRoleArn": args.execution_role_arn,
            },
        }
        digest = (
            verify_operational(**inputs, approved=args.approved_sha256)
            if args.approved_sha256 is not None
            else seal_operational(**inputs)
        )
    except Exception:
        print("Operational assembly review failed; no approval or AWS change was made")
        return 1
    print(json.dumps({"assembly_sha256": digest, "ready_to_apply": False}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
