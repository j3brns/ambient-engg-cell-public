"""Generated IAM ceilings preserve resource and delegation trust boundaries."""

import fnmatch
import json

import pytest

from infrastructure.bootstrap_policies import (
    application_boundary,
    build_policies,
    execution_statements,
    role_path,
    split_policies,
)

ACCOUNT = "111111111111"
BOUNDARY = f"arn:aws:iam::{ACCOUNT}:policy/ambient-application-boundary"


def statements():
    return execution_statements(ACCOUNT, BOUNDARY)


def matching(items, action, effect="Allow"):
    return [
        item
        for item in items
        if item["Effect"] == effect
        and any(fnmatch.fnmatchcase(action, pattern) for pattern in item["Action"])
    ]


def test_policy_documents_fit_iam_limits_and_have_no_blanket_grants():
    result = build_policies(ACCOUNT, BOUNDARY)
    assert 1 <= len(result["execution_policies"]) <= 10
    for policy in [*result["execution_policies"], result["application_boundary"]]:
        assert len(json.dumps(policy, separators=(",", ":"))) <= 6144
        assert policy["Version"] == "2012-10-17"
        assert all(
            not any("*" in action for action in item["Action"])
            for item in policy["Statement"]
            if item["Effect"] == "Allow"
        )
        assert "AdministratorAccess" not in json.dumps(policy)


def test_create_or_replace_boundary_requires_exact_policy():
    for action in ("iam:CreateRole", "iam:PutRolePermissionsBoundary"):
        grants = matching(statements(), action)
        assert len(grants) == 1
        assert grants[0]["Condition"] == {"StringEquals": {"iam:PermissionsBoundary": BOUNDARY}}
        assert grants[0]["Resource"] == [
            f"arn:aws:iam::{ACCOUNT}:role{role_path(BOUNDARY)}amb-sandbox-*"
        ]
    assert matching(statements(), "iam:DeleteRolePermissionsBoundary", "Deny")
    assert not matching(statements(), "iam:DeleteRolePermissionsBoundary")


def test_iam_mutations_cannot_reach_bootstrap_human_or_boundary_policy():
    deny = next(item for item in statements() if item["Sid"] == "NoIamOutsideApplicationRoles")
    assert deny["Effect"] == "Deny"
    assert deny["NotResource"] == [f"arn:aws:iam::{ACCOUNT}:role{role_path(BOUNDARY)}amb-sandbox-*"]
    assert matching(statements(), "iam:SetDefaultPolicyVersion", "Deny")
    assert matching(statements(), "sts:AssumeRole", "Deny")
    assert not matching(statements(), "iam:CreatePolicyVersion")


def test_service_passrole_is_bounded_and_excludes_cloudformation():
    grants = matching(statements(), "iam:PassRole")
    grants = [item for item in grants if item["Sid"] == "PassApplicationRoles"]
    assert len(grants) == 1
    assert grants[0]["Resource"] == [
        f"arn:aws:iam::{ACCOUNT}:role{role_path(BOUNDARY)}amb-sandbox-*"
    ]
    services = grants[0]["Condition"]["StringEquals"]["iam:PassedToService"]
    assert set(services) == {
        "lambda.amazonaws.com",
        "apigateway.amazonaws.com",
    }


def test_boundary_has_no_iam_sts_or_model_allow():
    items = application_boundary(ACCOUNT, BOUNDARY)["Statement"]
    for action in (
        "iam:PutRolePolicy",
        "sts:AssumeRole",
        "bedrock:InvokeModel",
        "bedrock:Converse",
        "bedrock-agentcore:InvokeAgentRuntime",
    ):
        assert not matching(items, action)
        assert matching(items, action, "Deny")
    assert matching(items, "s3:DeleteObject")
    assert matching(items, "lambda:InvokeFunction")
    assert matching(items, "logs:PutLogEvents")
    assert matching(items, "cloudfront:CreateInvalidation")


def test_kms_access_requires_service_and_restricted_context():
    items = application_boundary(ACCOUNT, BOUNDARY)["Statement"]
    grants = matching(items, "kms:Decrypt")
    assert len(grants) == 2
    assert all("kms:ViaService" in item["Condition"]["StringEquals"] for item in grants)
    assert any(
        item["Condition"].get("StringLike", {}).get("kms:EncryptionContext:aws:s3:arn")
        for item in grants
    )
    assert any(
        item["Condition"].get("ForAnyValue:StringEquals", {}).get("kms:ResourceAliases")
        == "alias/aws/dynamodb"
        for item in grants
    )


def test_mapping_creation_requires_sandbox_lambda_condition():
    grant = matching(statements(), "lambda:CreateEventSourceMapping")[0]
    assert grant["Resource"] == "*"
    assert (
        grant["Condition"]["ArnLike"]["lambda:FunctionArn"]
        == f"arn:aws:lambda:us-east-1:{ACCOUNT}:function:amb-sandbox-*"
    )


@pytest.mark.parametrize(
    "account,boundary",
    [
        ("123", BOUNDARY),
        (ACCOUNT, "*"),
        (ACCOUNT, "arn:aws:iam::222222222222:policy/other"),
    ],
)
def test_target_or_boundary_mismatch_rejected(account, boundary):
    with pytest.raises(ValueError):
        build_policies(account, boundary)


def test_oversized_single_statement_is_not_silently_emitted():
    with pytest.raises(ValueError):
        split_policies([{"Effect": "Allow", "Action": ["s3:GetObject"], "Resource": "x" * 7000}])


def test_role_mutation_requires_existing_boundary_and_fresh_path():
    for action in (
        "iam:PutRolePolicy",
        "iam:UpdateAssumeRolePolicy",
        "iam:DeleteRole",
        "iam:AttachRolePolicy",
    ):
        grants = matching(statements(), action)
        assert grants
        assert all(
            item["Condition"]["StringEquals"]["iam:PermissionsBoundary"] == BOUNDARY
            for item in grants
        )
        assert all(
            "/ambient-sandbox/" in resource for item in grants for resource in item["Resource"]
        )
    assert role_path(BOUNDARY) != role_path(BOUNDARY + "-other")


def test_new_bucket_creation_does_not_depend_on_existing_owner_context():
    grant = matching(statements(), "s3:CreateBucket")
    assert len(grant) == 1
    assert grant[0]["Resource"] == ["arn:aws:s3:::amb-sandbox-*"]
    assert grant[0]["Condition"] == {"StringEquals": {"aws:RequestedRegion": "us-east-1"}}


def test_cloudformation_can_resolve_only_the_bootstrap_version_parameter():
    expected = f"arn:aws:ssm:us-east-1:{ACCOUNT}:parameter/cdk-bootstrap/hnb659fds/version"
    for action in ("ssm:GetParameter", "ssm:GetParameters"):
        grants = matching(statements(), action)
        assert any(item["Resource"] == expected for item in grants)
        assert all(item["Resource"] != "*" for item in grants)
    bootstrap = next(item for item in statements() if item["Sid"] == "ReadBootstrapVersion")
    assert set(bootstrap["Action"]) == {"ssm:GetParameter", "ssm:GetParameters"}
    assert not matching(application_boundary(ACCOUNT, BOUNDARY)["Statement"], "ssm:GetParameters")


def test_cognito_passrole_exception_cannot_reach_other_application_or_bootstrap_roles():
    grants = matching(statements(), "iam:PassRole")
    cognito = next(item for item in grants if item["Sid"] == "PassCognitoAuthenticatedRole")
    prefix = f"arn:aws:iam::{ACCOUNT}:role{role_path(BOUNDARY)}"
    assert "Condition" not in cognito
    assert cognito["Action"] == ["iam:PassRole"]
    assert fnmatch.fnmatchcase(
        prefix + "amb-sandbox-ambsandboxAuthenticatedRole3108E559-JsWrxlXkq8zd",
        cognito["Resource"],
    )
    for role in (
        prefix + "amb-sandbox-job-worker",
        prefix + "amb-sandbox-MultiAgent-AuthenticatedRole",
        f"arn:aws:iam::{ACCOUNT}:role/amb-sandbox-ambsandboxAuthenticatedRole-other",
        f"arn:aws:iam::{ACCOUNT}:role/cdk-hnb659fds-cfn-exec-role-{ACCOUNT}-us-east-1",
        prefix.replace(ACCOUNT, "222222222222") + "amb-sandbox-ambsandboxAuthenticatedRole-other",
    ):
        assert not fnmatch.fnmatchcase(role, cognito["Resource"])


def test_api_gateway_welcome_contract_is_exact_and_logging_principal_only():
    items = application_boundary(ACCOUNT, BOUNDARY)["Statement"]
    grant = next(item for item in items if item["Sid"] == "ApiGatewayWelcomeValidation")
    resource = f"arn:aws:logs:us-east-1:{ACCOUNT}:log-group:/aws/apigateway/welcome"
    assert set(grant["Action"]) == {
        "logs:CreateLogGroup",
        "logs:DescribeLogStreams",
        "logs:FilterLogEvents",
    }
    assert grant["Resource"] == resource
    pattern = grant["Condition"]["ArnLike"]["aws:PrincipalArn"]
    role = f"arn:aws:iam::{ACCOUNT}:role{role_path(BOUNDARY)}"
    assert fnmatch.fnmatchcase(
        role + "amb-sandbox-MultiAgent-ambsandboxMultiAgentAPICloud-HBZsf56xddNT", pattern
    )
    for principal in (
        role + "amb-sandbox-AgentManagementRole",
        role + "amb-sandbox-MultiAgent-CustomBucketDeployment",
        role.replace(ACCOUNT, "222222222222")
        + "amb-sandbox-MultiAgent-ambsandboxMultiAgentAPICloud-X",
        f"arn:aws:iam::{ACCOUNT}:role/amb-sandbox-MultiAgent-ambsandboxMultiAgentAPICloud-X",
    ):
        assert not fnmatch.fnmatchcase(principal, pattern)
    assert not fnmatch.fnmatchcase(resource + "/other", grant["Resource"])
    normal = next(item for item in items if item["Sid"] == "logsRuntime")
    assert not any(fnmatch.fnmatchcase(resource, arn) for arn in normal["Resource"])
    stream = next(item for item in items if item["Sid"] == "ApiGatewayWelcomeStreams")
    assert stream["Condition"] == grant["Condition"]
    assert stream["Resource"] == resource + ":log-stream:*"
    assert set(stream["Action"]) == {
        "logs:CreateLogStream",
        "logs:PutLogEvents",
        "logs:GetLogEvents",
    }
    assert fnmatch.fnmatchcase(resource + ":log-stream:welcome", stream["Resource"])
    for unrelated in (resource + "-other:log-stream:welcome", resource + "/other:log-stream:x"):
        assert not fnmatch.fnmatchcase(unrelated, stream["Resource"])
    for action in ("logs:DeleteLogGroup", "logs:PutRetentionPolicy", "logs:PutSubscriptionFilter"):
        assert not matching([grant, stream], action)


def test_welcome_grants_cover_documented_api_logging_contract_without_wildcard_groups():
    items = application_boundary(ACCOUNT, BOUNDARY)["Statement"]
    group = next(item for item in items if item["Sid"] == "ApiGatewayWelcomeValidation")
    stream = next(item for item in items if item["Sid"] == "ApiGatewayWelcomeStreams")
    discovery = next(item for item in items if item["Sid"] == "LogDiscovery")
    assert set(group["Action"] + stream["Action"] + discovery["Action"]) == {
        "logs:CreateLogGroup",
        "logs:CreateLogStream",
        "logs:DescribeLogGroups",
        "logs:DescribeLogStreams",
        "logs:PutLogEvents",
        "logs:GetLogEvents",
        "logs:FilterLogEvents",
    }
    assert group["Resource"].endswith("log-group:/aws/apigateway/welcome")
    assert "*" not in group["Resource"]
    assert stream["Resource"].endswith("log-group:/aws/apigateway/welcome:log-stream:*")


def test_powertools_layer_read_is_exact_and_execution_only():
    resource = (
        "arn:aws:lambda:us-east-1:017000801446:layer:AWSLambdaPowertoolsPythonV3-python313-x86_64:7"
    )
    items = statements()
    grant = next(item for item in items if item["Sid"] == "ReadPowertoolsLayerVersion")
    assert grant["Effect"] == "Allow"
    assert grant["Action"] == ["lambda:GetLayerVersion"]
    assert grant["Resource"] == resource
    assert not matching(
        application_boundary(ACCOUNT, BOUNDARY)["Statement"], "lambda:GetLayerVersion"
    )
    original = split_policies([item for item in items if item is not grant])
    updated = split_policies(items)
    assert updated[:-1] == original[:-1]
    assert updated[-1]["Statement"] == original[-1]["Statement"] + [grant]


@pytest.mark.parametrize(
    "resource",
    [
        "arn:aws:lambda:us-east-1:017000801446:layer:AWSLambdaPowertoolsPythonV3-python313-x86_64:8",
        "arn:aws:lambda:us-east-1:017000801446:layer:AWSLambdaPowertoolsPythonV3-python313-x86_64",
        "arn:aws:lambda:us-east-2:017000801446:layer:AWSLambdaPowertoolsPythonV3-python313-x86_64:7",
        "arn:aws:lambda:us-east-1:222222222222:layer:AWSLambdaPowertoolsPythonV3-python313-x86_64:7",
        "arn:aws:lambda:us-east-1:017000801446:layer:AWSLambdaPowertoolsPythonV3-python313-arm64:7",
        "arn:aws:lambda:us-east-1:017000801446:layer:UnrelatedLayer:7",
    ],
)
def test_powertools_layer_read_rejects_other_versions_accounts_regions_and_layers(resource):
    grants = matching(statements(), "lambda:GetLayerVersion")
    assert not any(
        fnmatch.fnmatchcase(resource, pattern)
        for grant in grants
        for pattern in (
            grant["Resource"] if isinstance(grant["Resource"], list) else [grant["Resource"]]
        )
    )
