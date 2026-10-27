"""Shared offline CDK synthesis fixtures; no AWS lookups or credentials."""

import json
from pathlib import Path

import aws_cdk as cdk
import pytest
from aws_cdk import assertions
from aws_cdk import aws_s3_deployment as s3deploy
from cdk_nag import AwsSolutionsChecks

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
    context = json.loads((PROJECT_ROOT / "cdk.json").read_text())["context"]
    context["@aws-cdk/core:enablePartitionLiterals"] = request.param[0]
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
    return synthesize_platform(temporary, config, context)


def synthesize_platform(temporary, config, context=None):
    """Build real platform templates for explicit offline configurations."""
    frontend = temporary / "frontend"
    frontend.mkdir(exist_ok=True)
    (frontend / "index.html").write_text("offline synthesis fixture")
    context = context or json.loads((PROJECT_ROOT / "cdk.json").read_text())["context"]
    app = cdk.App(outdir=str(temporary / "out"), context=context)
    cdk.Aspects.of(app).add(AwsSolutionsChecks(verbose=True))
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
        if config.application_permissions_boundary_arn:
            apply_application_role_controls(
                base, config.application_permissions_boundary_arn, config.disable_agent_execution
            )
            apply_application_role_controls(
                stack, config.application_permissions_boundary_arn, config.disable_agent_execution
            )
        template = assertions.Template.from_stack(stack)
        app.synth()
    return template, temporary / "out"


@pytest.fixture(scope="module")
def platform_factory(tmp_path_factory):
    def create(config):
        return synthesize_platform(tmp_path_factory.mktemp("profile-cdk"), config)

    return create
