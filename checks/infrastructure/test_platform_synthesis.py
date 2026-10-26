"""Offline CDK contracts: no credentials, AWS lookups, or deployment required."""

import csv
import fnmatch
import json
from pathlib import Path

import aws_cdk as cdk
import pytest
from aws_cdk import assertions
from aws_cdk import aws_s3_deployment as s3deploy
from cdk_nag import AwsSolutionsChecks

from infrastructure.bootstrap_policies import role_path
from infrastructure.config import AppConfig, CognitoConfig, MonitoringConfig
from infrastructure.infrastructure_stack import InfrastructureStack
from infrastructure.multi_agent_stack import MultiAgentStack
from infrastructure.operations import apply_application_role_controls
from infrastructure.paths import FRONTEND_DIST, PROJECT_ROOT


@pytest.fixture(
    scope="module",
    params=[(True, False, False), (False, False, False), (True, True, False), (True, False, True)],
    ids=["partition-literal", "partition-token", "retained-data", "rehearsal"],
)
def platform(tmp_path_factory, request):
    temporary = tmp_path_factory.mktemp("offline-cdk")
    frontend = temporary / "frontend"
    frontend.mkdir()
    (frontend / "index.html").write_text("offline synthesis fixture")
    context = json.loads((PROJECT_ROOT / "cdk.json").read_text())["context"]
    context["@aws-cdk/core:enablePartitionLiterals"] = request.param[0]
    app = cdk.App(outdir=str(temporary / "out"), context=context)
    cdk.Aspects.of(app).add(AwsSolutionsChecks(verbose=True))
    config = AppConfig(
        stack_name="amb-sandbox" if request.param[2] else "react-starter",
        retain_data_on_delete=request.param[1],
        disable_agent_execution=request.param[2],
        enable_api_tracing=not request.param[2],
        application_permissions_boundary_arn=(
            "arn:aws:iam::111111111111:policy/rehearsal-boundary" if request.param[2] else None
        ),
        region="us-east-1",
        account="111111111111",
        monitoring=MonitoringConfig(alert_email="offline@example.com"),
        cognito=CognitoConfig(users=["offline@example.com"]),
    )
    environment = cdk.Environment(account=config.account, region=config.region)
    # Assets are packaged locally; substitute only the independently built UI.
    with pytest.MonkeyPatch.context() as patch:
        patch.chdir(temporary)
        original_asset = s3deploy.Source.asset
        patch.setattr(
            s3deploy.Source,
            "asset",
            lambda path, **kwargs: original_asset(
                str(frontend) if Path(path) == FRONTEND_DIST else path, **kwargs
            ),
        )
        base = InfrastructureStack(app, config.stack_name, app_config=config, env=environment)
        stack = MultiAgentStack(
            app,
            f"{config.stack_name}-MultiAgent",
            app_config=config,
            user_pool=base.user_pool,
            user_pool_client=base.user_pool_client,
            identity_pool=base.identity_pool,
            alerts_topic=base.alerts_topic,
            env=environment,
        )
        if config.disable_agent_execution:
            apply_application_role_controls(base, config.application_permissions_boundary_arn, True)
            apply_application_role_controls(
                stack, config.application_permissions_boundary_arn, True
            )
        template = assertions.Template.from_stack(stack)
        app.synth()
    return template, temporary / "out"


def test_platform_resources_and_queue_retry_contract(platform):
    template, _ = platform
    for kind, count in {
        "AWS::DynamoDB::Table": 6,
        "AWS::SQS::Queue": 3,
        "AWS::Bedrock::Guardrail": 1,
        "AWS::Lambda::EventSourceMapping": 1,
        "AWS::ApiGateway::Authorizer": 1,
    }.items():
        template.resource_count_is(kind, count)
    template.has_resource_properties(
        "AWS::SQS::Queue",
        {
            "VisibilityTimeout": 900,
            "SqsManagedSseEnabled": True,
            "RedrivePolicy": assertions.Match.object_like({"maxReceiveCount": 3}),
        },
    )
    template.has_resource_properties(
        "AWS::Lambda::EventSourceMapping",
        {
            "FunctionResponseTypes": ["ReportBatchItemFailures"],
            "BatchSize": 1,
        },
    )
    for policy in template.find_resources("AWS::SQS::QueuePolicy").values():
        assert any(
            s["Effect"] == "Deny" and s["Condition"]["Bool"]["aws:SecureTransport"] == "false"
            for s in policy["Properties"]["PolicyDocument"]["Statement"]
        )


def test_human_conversation_state_is_retained_with_expiry(platform):
    template, _ = platform
    tables = template.find_resources("AWS::DynamoDB::Table")
    for suffix in ["ConversationStoreTable", "ChatThreadsTable"]:
        table = next(value for key, value in tables.items() if suffix in key)
        assert table["Properties"]["TimeToLiveSpecification"] == {
            "AttributeName": "ttl",
            "Enabled": True,
        }
    template.has_resource_properties(
        "AWS::DynamoDB::Table",
        {
            "TimeToLiveSpecification": {"AttributeName": "expiration", "Enabled": True},
        },
    )


def test_bootstrap_permission_and_suppression_are_exact(platform):
    template, _ = platform
    policies = template.find_resources("AWS::IAM::Policy")
    provider = next(p for key, p in policies.items() if key.startswith("CustomCDKBucketDeployment"))
    statement = provider["Properties"]["PolicyDocument"]["Statement"][0]
    assert set(statement["Action"]) == {"s3:GetObject*", "s3:GetBucket*", "s3:List*"}
    expected_tokens = [
        {
            "Fn::Join": [
                "",
                [
                    "arn:",
                    {"Ref": "AWS::Partition"},
                    ":s3:::cdk-hnb659fds-assets-111111111111-us-east-1" + suffix,
                ],
            ]
        }
        for suffix in ["", "/*"]
    ]
    expected_literals = [
        "arn:aws:s3:::cdk-hnb659fds-assets-111111111111-us-east-1" + suffix for suffix in ["", "/*"]
    ]
    assert statement["Resource"] in [expected_tokens, expected_literals]
    suppressions = provider["Metadata"]["cdk_nag"]["rules_to_suppress"]
    asset_rule = next(
        s for s in suppressions if any("cdk-hnb659fds" in a for a in s.get("applies_to", []))
    )
    assert set(asset_rule["applies_to"]) == {
        "Resource::arn:<AWS::Partition>:s3:::cdk-hnb659fds-assets-111111111111-us-east-1/*",
        "Resource::arn:aws:s3:::cdk-hnb659fds-assets-111111111111-us-east-1/*",
    }


def test_nag_has_no_unsuppressed_errors(platform):
    _, output = platform
    errors = []
    for report in output.glob("*NagReport.csv"):
        errors.extend(
            row
            for row in csv.DictReader(report.open())
            if row["Compliance"] == "Non-Compliant" and row["Rule Level"] == "Error"
        )
    assert not errors


def test_runtime_invocation_is_region_and_account_scoped(platform):
    template, _ = platform
    invokes = []
    for policy in template.find_resources("AWS::IAM::Policy").values():
        for statement in policy["Properties"]["PolicyDocument"]["Statement"]:
            if statement["Action"] == "bedrock-agentcore:InvokeAgentRuntime":
                invokes.append(statement)
    assert len(invokes) == 2
    for statement in invokes:
        assert statement["Resource"] == [
            "arn:aws:bedrock-agentcore:us-east-1:111111111111:runtime/*",
            "arn:aws:bedrock-agentcore:us-east-1:111111111111:runtime/*/runtime-endpoint/*",
        ]
    for method in template.find_resources("AWS::ApiGateway::Method").values():
        properties = method["Properties"]
        if properties["HttpMethod"] != "OPTIONS":
            assert properties["AuthorizationType"] == "COGNITO_USER_POOLS"
            assert "AuthorizerId" in properties


def test_lambda_handlers_use_the_installable_platform_package(platform):
    template, _ = platform
    functions = template.find_resources("AWS::Lambda::Function")
    application_functions = [
        function["Properties"]
        for function in functions.values()
        if function["Properties"].get("Handler", "").startswith("ambient_cell.")
    ]
    assert len(application_functions) == 9
    assert {function["Handler"] for function in application_functions} == {
        f"ambient_cell.platform.{module}.handler"
        for module in [
            "agent_management",
            "job_management",
            "job_execution",
            "scheduler",
            "conversation_management",
            "signal_management",
            "signal_processor",
            "chat_execution",
            "chat_management",
        ]
    }


def test_storage_lifecycle_and_operational_alarms(platform):
    template, out = platform
    tables = template.find_resources("AWS::DynamoDB::Table")
    retained = next(iter(tables.values()))["Properties"]["DeletionProtectionEnabled"]
    assert all(
        table["DeletionPolicy"] == ("Retain" if retained else "Delete") for table in tables.values()
    )
    assert all(
        table["Properties"]["PointInTimeRecoverySpecification"]["PointInTimeRecoveryEnabled"]
        for table in tables.values()
    )
    buckets = template.find_resources("AWS::S3::Bucket")
    assert len(buckets) == 5
    assert all(
        bucket["DeletionPolicy"] == ("Retain" if retained else "Delete")
        for bucket in buckets.values()
    )
    rules = [
        rule
        for bucket in buckets.values()
        for rule in bucket["Properties"]["LifecycleConfiguration"]["Rules"]
    ]
    assert all(
        rule["Status"] == "Enabled"
        and rule["AbortIncompleteMultipartUpload"]["DaysAfterInitiation"] == 1
        for rule in rules
    )
    assert sorted(rule["ExpirationInDays"] for rule in rules if "ExpirationInDays" in rule) == [
        7,
        30,
        90,
        90,
    ]
    assert len(template.find_resources("AWS::CloudWatch::Alarm")) == 30
    assert len(template.find_resources("AWS::Logs::MetricFilter")) == 9
    for function in template.find_resources("AWS::Lambda::Function").values():
        if "FunctionName" not in function["Properties"]:
            assert function["Properties"]["LoggingConfig"]["LogGroup"]
    for group in template.find_resources("AWS::Logs::LogGroup").values():
        assert group["Properties"]["RetentionInDays"] in (7, 14)
    for alarm in template.find_resources("AWS::CloudWatch::Alarm").values():
        assert alarm["Properties"]["AlarmActions"]
        assert alarm["Properties"]["TreatMissingData"] == "notBreaching"
    base_path = next(path for path in out.glob("*.template.json") if "-MultiAgent" not in path.name)
    base = json.loads(base_path.read_text())
    pool = next(v for v in base["Resources"].values() if v["Type"] == "AWS::Cognito::UserPool")
    assert pool["DeletionPolicy"] == ("Retain" if retained else "Delete")

    users = [
        value
        for value in base["Resources"].values()
        if value["Type"] == "AWS::Cognito::UserPoolUser"
    ]
    assert users and all(
        user["DeletionPolicy"] == ("Retain" if retained else "Delete") for user in users
    )


def test_rehearsal_denies_are_present_at_role_creation(platform, request):
    _, output = platform
    rehearsal = request.node.callspec.params["platform"][2]
    for path in output.glob("*.template.json"):
        resources = json.loads(path.read_text())["Resources"]
        for resource in resources.values():
            if resource["Type"] != "AWS::IAM::Role":
                continue
            policies = resource.get("Properties", {}).get("Policies", [])
            denies = [
                statement
                for policy in policies
                for statement in policy["PolicyDocument"]["Statement"]
                if statement.get("Effect") == "Deny"
                and statement.get("Resource") == "*"
                and set(statement.get("Action", [])) >= {"bedrock:*", "bedrock-agentcore:*"}
                and "Condition" not in statement
            ]
            assert bool(denies) == rehearsal
            expected = "arn:aws:iam::111111111111:policy/rehearsal-boundary" if rehearsal else None
            assert resource.get("Properties", {}).get("PermissionsBoundary") == expected
            if expected:
                assert resource["Properties"]["Path"] == role_path(expected)


def test_application_log_groups_have_explicit_lifecycle(platform):
    template, _ = platform
    resources = template.to_json()["Resources"]
    retained = next(item for item in resources.values() if item["Type"] == "AWS::DynamoDB::Table")[
        "Properties"
    ]["DeletionProtectionEnabled"]
    count = 0
    for function in resources.values():
        props = function.get("Properties", {})
        if function["Type"] != "AWS::Lambda::Function" or not props.get("Handler", "").startswith(
            "ambient_cell."
        ):
            continue
        count += 1
        reference = props["LoggingConfig"]["LogGroup"]["Ref"]
        group = resources[reference]
        assert group["Type"] == "AWS::Logs::LogGroup"
        assert group["Properties"]["LogGroupName"] == f"/aws/lambda/{props['FunctionName']}"
        assert group["Properties"]["RetentionInDays"] == 14
        assert group["DeletionPolicy"] == ("Retain" if retained else "Delete")
        assert group["UpdateReplacePolicy"] == ("Retain" if retained else "Delete")
    assert count == 9


def test_configured_boundary_applies_without_disabling_agent_execution(tmp_path):
    from aws_cdk import aws_iam as iam

    app = cdk.App(outdir=str(tmp_path / "out"))
    stack = cdk.Stack(
        app, "bounded", env=cdk.Environment(account="111111111111", region="us-east-1")
    )
    iam.Role(stack, "Role", assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"))
    boundary = "arn:aws:iam::111111111111:policy/approved-boundary"
    apply_application_role_controls(stack, boundary, False)
    template = assertions.Template.from_stack(stack)
    template.has_resource_properties("AWS::IAM::Role", {"PermissionsBoundary": boundary})
    role = next(iter(template.find_resources("AWS::IAM::Role").values()))
    assert "Policies" not in role["Properties"]


def test_synthesized_iam_actions_use_valid_bedrock_prefix(platform):
    template, _ = platform
    serialized = json.dumps(template.to_json())
    assert "bedrock-agent-runtime:" not in serialized
    assert "bedrock-agent:" not in serialized


@pytest.mark.parametrize(
    "changes",
    [
        {"disable_agent_execution": True},
        {"enable_api_tracing": "false"},
        {"application_permissions_boundary_arn": "arn:aws:iam::222222222222:policy/foreign"},
    ],
)
def test_invalid_execution_controls_fail_before_synthesis(changes):
    with pytest.raises(ValueError):
        AppConfig(
            stack_name="amb-sandbox",
            account="111111111111",
            region="us-east-1",
            monitoring=MonitoringConfig(alert_email="test@example.com"),
            cognito=CognitoConfig(users=["test@example.com"]),
            **changes,
        )


def test_identity_pool_passed_role_trust_stays_pool_bound_and_authenticated(platform):
    _, output = platform
    resources = next(
        json.loads(path.read_text())["Resources"]
        for path in output.glob("*.template.json")
        if any(
            item["Type"] == "AWS::Cognito::IdentityPoolRoleAttachment"
            for item in json.loads(path.read_text())["Resources"].values()
        )
    )
    attachment = next(
        item["Properties"]
        for item in resources.values()
        if item["Type"] == "AWS::Cognito::IdentityPoolRoleAttachment"
    )
    role_id = attachment["Roles"]["authenticated"]["Fn::GetAtt"][0]
    trust = resources[role_id]["Properties"]["AssumeRolePolicyDocument"]["Statement"]
    assert trust == [
        {
            "Effect": "Allow",
            "Action": "sts:AssumeRoleWithWebIdentity",
            "Principal": {"Federated": "cognito-identity.amazonaws.com"},
            "Condition": {
                "StringEquals": {
                    "cognito-identity.amazonaws.com:aud": attachment["IdentityPoolId"]
                },
                "ForAnyValue:StringLike": {"cognito-identity.amazonaws.com:amr": "authenticated"},
            },
        }
    ]


def test_frontend_helper_layer_name_stays_inside_execution_policy_scope(platform):
    template, _ = platform
    layers = template.find_resources("AWS::Lambda::LayerVersion")
    assert len(layers) == 1
    name = next(iter(layers.values()))["Properties"]["LayerName"]
    stack_name = "amb-sandbox" if name.startswith("amb-sandbox-") else "react-starter"
    assert name == f"{stack_name}-FrontendDeploymentAwsCli"
    assert len(name) <= 140
    if stack_name == "amb-sandbox":
        from infrastructure.bootstrap_policies import execution_statements

        grants = [
            item
            for item in execution_statements(
                "111111111111", "arn:aws:iam::111111111111:policy/rehearsal-boundary"
            )
            if item["Effect"] == "Allow" and "lambda:PublishLayerVersion" in item["Action"]
        ]
        arn = f"arn:aws:lambda:us-east-1:111111111111:layer:{name}"
        assert any(
            fnmatch.fnmatchcase(arn, resource) for grant in grants for resource in grant["Resource"]
        )


def test_helper_log_groups_cannot_be_recreated_by_late_delivery(platform, request):
    template, _ = platform
    resources = template.to_json()["Resources"]
    helpers = [
        r
        for r in resources.values()
        if r["Type"] == "AWS::Lambda::Function" and "FunctionName" not in r["Properties"]
    ]
    assert len(helpers) == (1 if request.node.callspec.params["platform"][1] else 2)
    helper_role_ids = set()
    for function in helpers:
        props = function["Properties"]
        group = resources[props["LoggingConfig"]["LogGroup"]["Ref"]]
        assert group["Type"] == "AWS::Logs::LogGroup"
        assert group["Properties"]["RetentionInDays"] == 14
        role_id = props["Role"]["Fn::GetAtt"][0]
        helper_role_ids.add(role_id)
        statements = [
            st
            for p in resources[role_id]["Properties"]["Policies"]
            for st in p["PolicyDocument"]["Statement"]
        ]
        assert (
            statements.count({"Effect": "Deny", "Action": ["logs:CreateLogGroup"], "Resource": "*"})
            == 1
        )
        for action in ("logs:CreateLogStream", "logs:PutLogEvents"):
            assert not any(
                st["Effect"] == "Deny"
                and any(fnmatch.fnmatchcase(action, pattern) for pattern in st["Action"])
                for st in statements
            )
    for name, role in template.find_resources("AWS::IAM::Role").items():
        if name not in helper_role_ids:
            assert "logs:CreateLogGroup" not in json.dumps(role["Properties"].get("Policies", []))


def test_generic_provider_controls_preserve_existing_policies_and_repeat_visits(tmp_path):
    from infrastructure.operations import ApplicationRoleControls

    (tmp_path / "index.js").write_text("exports.handler = async () => {};\n")
    app = cdk.App(outdir=str(tmp_path / "out"))
    stack = cdk.Stack(app, "PreserveProvider")
    existing = {"Effect": "Deny", "Action": ["iam:PassRole"], "Resource": "*"}
    provider = cdk.CustomResourceProvider(
        stack,
        "Custom::S3AutoDeleteObjectsCustomResourceProvider",
        code_directory=str(tmp_path),
        runtime=cdk.CustomResourceProviderRuntime.NODEJS_22_X,
        policy_statements=[existing],
    )
    role = provider.node.find_child("Role")
    controls = ApplicationRoleControls("arn:aws:iam::111111111111:policy/test", True)
    controls.visit(role)
    controls.visit(role)
    result = next(
        iter(assertions.Template.from_stack(stack).find_resources("AWS::IAM::Role").values())
    )
    statements = result["Properties"]["Policies"][0]["PolicyDocument"]["Statement"]
    assert statements.count(existing) == 1
    assert len(statements) == 2
    assert set(statements[1]["Action"]) == {"bedrock:*", "bedrock-agentcore:*"}
