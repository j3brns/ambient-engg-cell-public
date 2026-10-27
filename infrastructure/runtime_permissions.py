# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Account rendering and region-scoped AgentCore runtime permissions.

Builder functions receive the owning stack as their construct scope. This keeps
logical IDs stable while the orchestrator controls dependency ordering.
"""

from typing import List, Optional

from aws_cdk import Token

from .agent_access import runtime_resources


def nag_account(stack) -> str:
    """The account id as cdk-nag renders it in IAM5 finding text.

    When the stack is environment-bound (AWS credentials or an
    explicit env resolved a concrete account at synth time),
    `stack.account` is the literal 12-digit id and cdk-nag prints it
    verbatim. When synthesizing environment-agnostically (fresh
    clone, no AWS session - a fully supported `cdk synth` mode),
    `stack.account` is an unresolved token that renders into the
    template as `{"Ref": "AWS::AccountId"}`, which cdk-nag prints
    as the placeholder `<AWS::AccountId>`. Suppression `appliesTo`
    strings must match the printed form exactly, so any suppression
    embedding the account must go through this helper or it will
    silently stop matching the moment synth runs without
    credentials - failing the build out of the box.
    """
    if Token.is_unresolved(stack.account):
        return "<AWS::AccountId>"
    return stack.account


def nag_region(stack) -> str:
    """Region as cdk-nag renders it in finding text (see nag_account)."""
    if Token.is_unresolved(stack.region):
        return "<AWS::Region>"
    return stack.region


def agent_runtime_resource_arns(stack, account: Optional[str] = None) -> List[str]:
    """Build the resource ARN list for bedrock-agentcore:InvokeAgentRuntime.

    Always includes this stack's own deploy region, plus any region
    listed in `allowed_agent_regions` (config.yml) - covering the case
    where an operator registers an AgentCore runtime in a different
    region than the backend stack without granting a bare `*` region
    wildcard. Each region contributes both the runtime resource and
    the runtime-endpoint resource, since InvokeAgentRuntime authorizes
    against both.

    `account` defaults to `stack.account` (correct for real IAM policy
    resources, where an unresolved token becomes a CFN intrinsic).
    Pass `nag_account(stack)` instead when building cdk-nag
    suppression strings, which must match the rendered finding text.
    """
    account = stack.account if account is None else account
    regions = {stack.region, *(stack.config.allowed_agent_regions or [])}
    resources: List[str] = []
    for region in sorted(regions):
        resources.append(f"arn:aws:bedrock-agentcore:{region}:{account}:runtime/*")
        resources.append(
            f"arn:aws:bedrock-agentcore:{region}:{account}:runtime/*/runtime-endpoint/*"
        )
    return resources


def execution_runtime_resources(stack) -> list[str]:
    """Operational profiles bind only the selected runtime to the matching caller."""
    if stack.config.enable_agent_features:
        return runtime_resources(stack.config.agent_runtime_arn)
    return agent_runtime_resource_arns(stack)


def execution_runtime_conditions(stack, caller: str) -> dict | None:
    if stack.config.enable_agent_features:
        return {"ArnEquals": {"aws:PrincipalArn": stack.config.agent_caller_role_arns[caller]}}
    return None
