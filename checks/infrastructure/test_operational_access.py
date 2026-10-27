"""An operational profile opens only two exact callers to one reviewed runtime."""

import fnmatch
import json

import pytest

from infrastructure.agent_access import build_platform_policies, runtime_resources
from infrastructure.bootstrap_policies import build_policies, role_path
from infrastructure.config import AppConfig, CognitoConfig, MonitoringConfig
from scripts.sandbox_assembly import validate_templates

ACCOUNT = "111111111111"
BOUNDARY = f"arn:aws:iam::{ACCOUNT}:policy/rehearsal-boundary"
RUNTIME = f"arn:aws:bedrock-agentcore:us-east-1:{ACCOUNT}:runtime/ambient_hello-abcdefghij"
PREFIX = f"arn:aws:iam::{ACCOUNT}:role{role_path(BOUNDARY)}amb-sandbox-MultiAgent-ambsandbox"
CALLERS = {
    "chat_execution": PREFIX + "ChatExecutionRole3-abcdefghijkl",
    "job_execution": PREFIX + "TaskExecutionRoleF-abcdefghijkl",
}


def config(**changes):
    args = {
        "stack_name": "amb-sandbox",
        "account": ACCOUNT,
        "region": "us-east-1",
        "application_permissions_boundary_arn": BOUNDARY,
        "monitoring": MonitoringConfig(alert_email="offline@example.com"),
        "cognito": CognitoConfig(users=["offline@example.com"]),
        "enable_agent_features": True,
        "agent_runtime_arn": RUNTIME,
        "agent_caller_role_arns": CALLERS,
    }
    return AppConfig(**{**args, **changes})


def matches(statement, action, resource, caller):
    if not any(fnmatch.fnmatchcase(action, pattern) for pattern in statement["Action"]):
        return False
    resources = statement.get("Resource", statement.get("NotResource"))
    resources = resources if isinstance(resources, list) else [resources]
    match = any(fnmatch.fnmatchcase(resource, pattern) for pattern in resources)
    if match == ("NotResource" in statement):
        return False
    conditions = statement.get("Condition", {})
    for operator in ("ArnEquals", "ArnNotEquals"):
        if operator in conditions:
            principals = conditions[operator]["aws:PrincipalArn"]
            if (caller in principals) != (operator == "ArnEquals"):
                return False
    return True


def decision(statements, action, resource, caller):
    effects = {s["Effect"] for s in statements if matches(s, action, resource, caller)}
    return "allowed" if "Allow" in effects and "Deny" not in effects else "denied"


def test_default_policy_documents_remain_exactly_unchanged():
    assert build_platform_policies(ACCOUNT, BOUNDARY) == build_policies(ACCOUNT, BOUNDARY)


def test_operational_boundary_preserves_execution_policies_and_direct_model_denies():
    baseline = build_policies(ACCOUNT, BOUNDARY)
    updated = build_platform_policies(ACCOUNT, BOUNDARY, RUNTIME, CALLERS)
    assert updated["execution_policies"] == baseline["execution_policies"]
    before = baseline["application_boundary"]["Statement"]
    after = updated["application_boundary"]["Statement"]
    assert [s for s in before if s["Sid"] != "NoAdministrativeOrModelAuthority"] == [
        s for s in after[: len(before)] if s["Sid"] != "NoAdministrativeOrModelAuthority"
    ]
    assert len(json.dumps(updated["application_boundary"], separators=(",", ":"))) <= 6144
    for caller in CALLERS.values():
        for resource in runtime_resources(RUNTIME):
            assert (
                decision(after, "bedrock-agentcore:InvokeAgentRuntime", resource, caller)
                == "allowed"
            )
        for action in ["iam:PutRolePolicy", "sts:AssumeRole", "bedrock:InvokeModel"]:
            assert decision(after, action, "*", caller) == "denied"
        assert decision(after, "bedrock-agentcore:DeleteAgentRuntime", RUNTIME, caller) == "denied"
        assert (
            decision(after, "bedrock-agentcore:InvokeAgentRuntimeForUser", RUNTIME, caller)
            == "denied"
        )


@pytest.mark.parametrize(
    "caller",
    [
        None,
        PREFIX + "TaskExecutionRoleF-other",
        PREFIX + "ChatExecutionRole3-other",
        "arn:aws:iam::111111111111:role/admin",
    ],
)
def test_wrong_or_missing_principal_cannot_invoke_selected_runtime(caller):
    policy = build_platform_policies(ACCOUNT, BOUNDARY, RUNTIME, CALLERS)["application_boundary"]
    assert (
        decision(policy["Statement"], "bedrock-agentcore:InvokeAgentRuntime", RUNTIME, caller)
        == "denied"
    )


@pytest.mark.parametrize(
    "resource",
    [
        RUNTIME + "-other",
        RUNTIME + "/runtime-endpoint/OTHER",
        RUNTIME.replace("us-east-1", "us-west-2"),
        RUNTIME.replace(ACCOUNT, "222222222222"),
    ],
)
def test_selected_callers_cannot_invoke_other_runtime_endpoint_region_or_account(resource):
    policy = build_platform_policies(ACCOUNT, BOUNDARY, RUNTIME, CALLERS)["application_boundary"]
    for caller in CALLERS.values():
        assert (
            decision(policy["Statement"], "bedrock-agentcore:InvokeAgentRuntime", resource, caller)
            == "denied"
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"enable_agent_features": "true"},
        {"enable_agent_features": 1},
        {"disable_agent_execution": True},
        {"region": "us-west-2"},
        {"application_permissions_boundary_arn": None},
        {"stack_name": "other"},
        {"agent_runtime_arn": None},
        {"agent_caller_role_arns": None},
        {"agent_runtime_arn": RUNTIME + "*"},
        {"agent_runtime_arn": RUNTIME.rsplit("-", 1)[0]},
        {"agent_runtime_arn": RUNTIME + "/runtime-endpoint/DEFAULT"},
        {"agent_runtime_arn": RUNTIME.replace(ACCOUNT, "222222222222")},
        {"agent_caller_role_arns": {"chat_execution": CALLERS["chat_execution"]}},
        {"agent_caller_role_arns": {**CALLERS, "other": CALLERS["chat_execution"]}},
        {"agent_caller_role_arns": {**CALLERS, "job_execution": CALLERS["chat_execution"]}},
        {"agent_caller_role_arns": {**CALLERS, "job_execution": CALLERS["job_execution"] + "*"}},
        {
            "agent_caller_role_arns": {
                **CALLERS,
                "chat_execution": CALLERS["chat_execution"].replace(role_path(BOUNDARY), "/"),
            }
        },
        {"enable_agent_features": False},
    ],
)
def test_partial_or_unsafe_profiles_fail_before_synthesis(changes):
    with pytest.raises(ValueError):
        config(**changes)


@pytest.fixture(scope="module")
def operational(platform_factory):
    return platform_factory(config())


def test_only_operational_execution_roles_receive_runtime_exception(operational):
    template, _ = operational
    resources = template.to_json()["Resources"]
    roles = {name: r for name, r in resources.items() if r["Type"] == "AWS::IAM::Role"}
    assert len(roles) == 12
    selected = {
        "ChatExecutionRole": CALLERS["chat_execution"],
        "TaskExecutionRole": CALLERS["job_execution"],
    }
    for logical, role in roles.items():
        statements = [
            s
            for p in role["Properties"].get("Policies", [])
            for s in p["PolicyDocument"]["Statement"]
        ]
        assert role["Properties"]["PermissionsBoundary"] == BOUNDARY
        assert role["Properties"]["Path"] == role_path(BOUNDARY)
        is_selected = any(name in logical for name in selected)
        assert any(s["Effect"] == "Deny" and "bedrock:*" in s["Action"] for s in statements)
        assert (
            any(
                s["Effect"] == "Deny"
                and "bedrock-agentcore:*" in s["Action"]
                and s.get("Resource") == "*"
                for s in statements
            )
            is not is_selected
        )
        if is_selected:
            assert any(s.get("NotResource") == runtime_resources(RUNTIME) for s in statements)
    invokes = [
        s
        for r in resources.values()
        if r["Type"] == "AWS::IAM::Policy"
        for s in r["Properties"]["PolicyDocument"]["Statement"]
        if "bedrock-agentcore:InvokeAgentRuntime" in s["Action"]
    ]
    assert len(invokes) == 2
    assert {s["Condition"]["ArnEquals"]["aws:PrincipalArn"] for s in invokes} == set(
        CALLERS.values()
    )
    assert all(s["Resource"] == runtime_resources(RUNTIME) for s in invokes)


def test_operational_profile_enables_bounded_jobs_without_reserved_capacity(operational):
    template, _ = operational
    resources = template.to_json()["Resources"]
    worker = next(
        r
        for r in resources.values()
        if r["Type"] == "AWS::Lambda::Function"
        and r["Properties"].get("FunctionName") == "amb-sandbox-job-execution"
    )
    assert "ReservedConcurrentExecutions" not in worker["Properties"]
    mappings = [
        r["Properties"]
        for r in resources.values()
        if r["Type"] == "AWS::Lambda::EventSourceMapping"
    ]
    assert len(mappings) == 1 and mappings[0].get("Enabled", True) is True
    assert mappings[0]["ScalingConfig"] == {"MaximumConcurrency": 2}
    rules = [
        r["Properties"]
        for r in resources.values()
        if r["Type"] == "AWS::Events::Rule" and "ScheduleExpression" in r["Properties"]
    ]
    assert len(rules) == 1 and rules[0]["State"] == "ENABLED"


def test_first_creation_rehearsal_validator_still_rejects_operational_assembly(operational):
    _, output = operational
    with pytest.raises(ValueError, match="explicitly disabled"):
        validate_templates(output, ACCOUNT, BOUNDARY)


def test_bootstrap_operational_inputs_must_match_sealed_descriptor():
    from infrastructure.agent_access import validate_review_access

    runtime = "arn:aws:bedrock-agentcore:us-east-1:111111111111:runtime/agent-abcdefghij"
    callers = {"chat_execution": "chat", "job_execution": "job"}
    descriptor = {
        "operational_access": {"agent_runtime_arn": runtime, "agent_caller_role_arns": callers}
    }
    validate_review_access({}, None, None)
    validate_review_access(descriptor, runtime, callers)
    for sealed, target, roles in [
        ({}, runtime, callers),
        (descriptor, None, None),
        (descriptor, runtime + "x", callers),
        (descriptor, runtime, {**callers, "chat_execution": "other"}),
    ]:
        with pytest.raises(ValueError, match="differ"):
            validate_review_access(sealed, target, roles)
