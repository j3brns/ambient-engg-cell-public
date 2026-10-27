# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Scheduler, operator outputs, and reviewed CDK security exceptions.

Builder functions receive the owning stack as their construct scope. This keeps
logical IDs stable while the orchestrator controls dependency ordering.
"""

import jsii
from aws_cdk import (
    Aspects,
    CfnOutput,
    CfnResource,
    CustomResourceProviderBase,
    Duration,
    IAspect,
    RemovalPolicy,
)
from aws_cdk import aws_cloudwatch as cloudwatch
from aws_cdk import aws_cloudwatch_actions as actions
from aws_cdk import aws_events as events
from aws_cdk import aws_events_targets as targets
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_logs as logs
from aws_cdk import aws_ssm as ssm
from cdk_nag import NagSuppressions

from . import runtime_permissions
from .agent_access import execution_denies
from .bootstrap_policies import role_path


def application_log_group(stack, function_name: str):
    """Explicit application log lifecycle, without a retention custom resource."""
    return logs.LogGroup(
        stack,
        f"{stack.config.stack_name}-{function_name}-Logs",
        log_group_name=f"/aws/lambda/{stack.config.stack_name}-{function_name}",
        retention=logs.RetentionDays.TWO_WEEKS,
        removal_policy=RemovalPolicy.RETAIN
        if stack.config.retain_data_on_delete
        else RemovalPolicy.DESTROY,
    )


def create_scheduler_rule(stack):
    """Create CloudWatch Events rule for job scheduling"""
    rule = events.Rule(
        stack,
        f"{stack.config.stack_name}-SchedulerRule",
        schedule=events.Schedule.rate(Duration.minutes(1)),
        description="Trigger scheduler function every minute for job scheduling",
        enabled=False if stack.config.disable_agent_execution else None,
    )

    rule.add_target(targets.LambdaFunction(stack.scheduler_function))


def helper_log_creation_deny() -> dict:
    """Helpers write to precreated groups; late delivery must not recreate deleted groups."""
    return {"Effect": "Deny", "Action": ["logs:CreateLogGroup"], "Resource": "*"}


def configure_helper_logs(stack):
    """Keep helper groups CloudFormation-owned throughout creation and rollback."""
    # An embedded role policy persists for the role's lifetime; a separate policy
    # resource could disappear during rollback while logging credentials still work.
    deployment_role = stack._bucket_deployment.handler_role.node.default_child
    if not isinstance(deployment_role, iam.CfnRole):
        raise ValueError("Unreviewed BucketDeployment helper role")
    deployment_role.policies = [
        *(deployment_role.policies or []),
        iam.CfnRole.PolicyProperty(
            policy_name="ambient-helper-log-group-ownership",
            policy_document={"Version": "2012-10-17", "Statement": [helper_log_creation_deny()]},
        ),
    ]
    for resource in list(stack.node.find_all()):
        if (
            not isinstance(resource, CfnResource)
            or resource.cfn_resource_type != "AWS::Lambda::Function"
        ):
            continue
        if "CustomCDKBucketDeployment" in resource.node.path:
            continue
        if isinstance(resource, lambda_.CfnFunction) and resource.function_name is not None:
            continue
        provider = resource.node.scope
        if (
            not isinstance(provider, CustomResourceProviderBase)
            or provider.node.id != "Custom::S3AutoDeleteObjectsCustomResourceProvider"
            or resource.node.id != "Handler"
        ):
            raise ValueError("Unreviewed low-level helper log provider")
        provider.add_to_role_policy(helper_log_creation_deny())
        group = logs.LogGroup(
            stack,
            "HelperLogs" + resource.node.addr,
            log_group_name="/ambient/" + stack.stack_name + "/helpers/" + resource.node.addr,
            retention=logs.RetentionDays.TWO_WEEKS,
            removal_policy=RemovalPolicy.RETAIN
            if stack.config.retain_data_on_delete
            else RemovalPolicy.DESTROY,
        )
        resource.add_property_override("LoggingConfig.LogGroup", group.log_group_name)


def create_operational_alarms(stack):
    """Alert on Lambda failures/throttles, queued work age and DLQ messages."""
    if not stack.config.monitoring.enable_cloudwatch_alerts:
        return
    target = actions.SnsAction(stack.alerts_topic)
    functions = [
        stack.agent_management_function,
        stack.task_management_function,
        stack.task_execution_function,
        stack.scheduler_function,
        stack.conversation_management_function,
        stack.signal_management_function,
        stack.signal_processor_function,
        stack.chat_execution_function,
        stack.chat_management_function,
    ]
    for function in functions:
        # Application-caught errors need a log-derived metric; Lambda Errors alone
        # misses HTTP 500 responses and partial SQS batch failures.
        name = function.node.id
        group = logs.LogGroup.from_log_group_name(
            stack, name + "ObservedLogs", "/aws/lambda/" + function.function_name
        )
        failures = logs.MetricFilter(
            stack,
            name + "ErrorMetric",
            log_group=group,
            filter_pattern=logs.FilterPattern.string_value("$.level", "=", "ERROR"),
            metric_namespace="AmbientOperations",
            metric_name=name + "LoggedErrors",
            metric_value="1",
        )
        failures.node.add_dependency(function)
        for suffix, metric in (
            ("Errors", function.metric_errors()),
            ("Throttles", function.metric_throttles()),
            ("LoggedErrors", failures.metric()),
        ):
            alarm = cloudwatch.Alarm(
                stack,
                name + suffix + "Alarm",
                metric=metric,
                threshold=1,
                evaluation_periods=1,
                treat_missing_data=cloudwatch.TreatMissingData.NOT_BREACHING,
            )
            alarm.add_alarm_action(target)
    for name, queue in (
        ("Job", stack.job_execution_queue),
        ("WorkerDeadLetter", stack.job_execution_dlq),
        ("AsyncDeadLetter", stack.async_invoke_dlq),
    ):
        metric = (
            queue.metric_approximate_age_of_oldest_message()
            if name == "Job"
            else queue.metric_approximate_number_of_messages_visible()
        )
        alarm = cloudwatch.Alarm(
            stack,
            name + "BacklogAlarm",
            metric=metric,
            threshold=600 if name == "Job" else 1,
            evaluation_periods=1,
            treat_missing_data=cloudwatch.TreatMissingData.NOT_BREACHING,
        )
        alarm.add_alarm_action(target)


def create_outputs(stack):
    """Create CloudFormation outputs"""
    CfnOutput(
        stack,
        "UserInterfaceDomainName",
        value=f"https://{stack.distribution.distribution_domain_name}",
        description="CloudFront distribution URL for the web application",
    )

    CfnOutput(
        stack,
        "MultiAgentApiEndpoint",
        value=stack.api_gateway.url,
        description="Multi-Agent Platform API endpoint",
    )

    CfnOutput(
        stack,
        "MultiAgentApiViaCloudFront",
        value=f"https://{stack.distribution.distribution_domain_name}/api",
        description="Multi-Agent Platform API endpoint via CloudFront",
    )

    CfnOutput(
        stack,
        "AgentRegistryTableName",
        value=stack.agent_registry_table.table_name,
        description="Agent Registry DynamoDB table name",
    )

    CfnOutput(
        stack,
        "TaskRegistryTableName",
        value=stack.task_registry_table.table_name,
        description="Job Registry DynamoDB table name",
    )

    CfnOutput(
        stack,
        "ConversationStoreTableName",
        value=stack.conversation_store_table.table_name,
        description="Conversation Store DynamoDB table name",
    )

    CfnOutput(
        stack,
        "SignalUploadsBucketName",
        value=stack.signal_uploads_bucket.bucket_name,
        description=(
            "The only S3 bucket ambient signals may watch. Upload "
            "sample files here to trigger s3_file_upload signals."
        ),
    )

    CfnOutput(
        stack,
        "AgentGuardrailId",
        value=stack.agent_guardrail.attr_guardrail_id,
        description=(
            "Bedrock Guardrail id. Copy into agent/config.yaml's "
            "aws.bedrock.guardrail_id so the example agent applies "
            "it to every model invocation."
        ),
    )

    CfnOutput(
        stack,
        "AgentGuardrailVersion",
        value=stack.agent_guardrail_version.attr_version,
        description=(
            "Bedrock Guardrail version. Copy into agent/config.yaml's "
            "aws.bedrock.guardrail_version."
        ),
    )

    # Store API endpoint in SSM for frontend access
    ssm.StringParameter(
        stack,
        f"{stack.config.stack_name}-MultiAgentApiParam",
        parameter_name=f"/{stack.config.stack_name}/multi-agent-api-endpoint",
        string_value=f"https://{stack.distribution.distribution_domain_name}/api",
        description="Multi-Agent Platform API endpoint via CloudFront",
    )


def add_nag_suppressions(stack):
    """Add cdk-nag suppressions for acceptable findings"""

    NagSuppressions.add_stack_suppressions(
        stack,
        [
            {
                "id": "AwsSolutions-IAM4",
                "reason": "AWS managed policies are acceptable for Lambda basic execution and API Gateway CloudWatch logging",
                "appliesTo": [
                    "Policy::arn:<AWS::Partition>:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole",
                    "Policy::arn:<AWS::Partition>:iam::aws:policy/service-role/AmazonAPIGatewayPushToCloudWatchLogs",
                ],
            },
            {
                # Scoped to the exact finding strings cdk-nag emits
                # for this stack (confirmed via `cdk synth`) rather
                # than a blanket, stack-wide suppression with no
                # `appliesTo` - that would silence every current AND
                # FUTURE wildcard finding, masking accidental
                # over-broad grants added later. Resource identities are derived from their
                # owning constructs so renamed stacks keep exact scope.
                # Review new wildcard grants independently.
                "id": "AwsSolutions-IAM5",
                "reason": "DynamoDB GSI grants (table + all indexes), S3 bucket-deployment/signal-processing actions scoped to specific buckets, and the CDK asset bucket used by BucketDeployment all require a trailing wildcard by construct design",
                "appliesTo": [
                    "Action::s3:Abort*",
                    "Action::s3:DeleteObject*",
                    "Action::s3:GetBucket*",
                    "Action::s3:GetObject*",
                    "Action::s3:List*",
                    f"Resource::<{stack.get_logical_id(stack.agent_registry_table.node.default_child)}.Arn>/index/*",
                    f"Resource::<{stack.get_logical_id(stack.ambient_signals_table.node.default_child)}.Arn>/index/*",
                    f"Resource::<{stack.get_logical_id(stack.chat_execution_function.node.default_child)}.Arn>:*",
                    f"Resource::<{stack.get_logical_id(stack.chat_threads_table.node.default_child)}.Arn>/index/*",
                    f"Resource::<{stack.get_logical_id(stack.conversation_store_table.node.default_child)}.Arn>/index/*",
                    f"Resource::<{stack.get_logical_id(stack.signal_uploads_bucket.node.default_child)}.Arn>/*",
                    f"Resource::<{stack.get_logical_id(stack.task_registry_table.node.default_child)}.Arn>/index/*",
                    f"Resource::<{stack.get_logical_id(stack.website_bucket.node.default_child)}.Arn>/*",
                    # AgentCore runtime ARNs still need a trailing
                    # `runtime/*` wildcard per allowed region (the
                    # runtime id itself isn't known at synth time).
                    # Mirrors `_agent_runtime_resource_arns()`, so
                    # this list grows/shrinks with `allowed_agent_regions`;
                    # account rendered via _nag_account() to match
                    # cdk-nag's finding text in both synth modes.
                    *[
                        f"Resource::{arn}"
                        for arn in runtime_permissions.agent_runtime_resource_arns(
                            stack, account=runtime_permissions.nag_account(stack)
                        )
                    ],
                    f"Resource::arn:aws:bedrock:{stack.region}::foundation-model/anthropic.claude-*",
                    f"Resource::arn:aws:bedrock:{stack.region}::foundation-model/us.anthropic.claude-*",
                    f"Resource::arn:aws:bedrock:{stack.region}:{runtime_permissions.nag_account(stack)}:agent-alias/*/*",
                    f"Resource::arn:aws:bedrock:{stack.region}:{runtime_permissions.nag_account(stack)}:agent/*",
                    f"Resource::arn:aws:bedrock:{stack.region}:{runtime_permissions.nag_account(stack)}:inference-profile/us.anthropic.claude-*",
                    # CDK's built-in BucketDeployment custom resource
                    # (react-starter-UserInterfaceDeployment below)
                    # generates its own Lambda service role with a
                    # `Resource::*` statement that isn't covered by
                    # the resource-scoped suppression further down
                    # despite `apply_to_children=True` - it's on a
                    # sibling custom-resource-provider construct, not
                    # a child of `_bucket_deployment` itself. Not
                    # something this stack's own code grants.
                    "Resource::*",
                ],
            },
            {
                "id": "AwsSolutions-APIG2",
                "reason": "Request validation is enabled at the API level; Lambda functions perform additional validation",
            },
            {
                "id": "AwsSolutions-L1",
                "reason": "Python 3.13 is the latest supported runtime; cdk-nag may not recognize it yet",
            },
        ],
    )

    # Suppress specific resource wildcards for bucket deployment
    if hasattr(stack, "_bucket_deployment"):
        NagSuppressions.add_resource_suppressions(
            stack._bucket_deployment,
            [
                {
                    "id": "AwsSolutions-IAM5",
                    "reason": "CDK BucketDeployment requires these permissions to deploy assets",
                },
                {
                    "id": "AwsSolutions-L1",
                    "reason": "CDK BucketDeployment uses a managed Lambda function with its own runtime lifecycle",
                },
            ],
            apply_to_children=True,
        )

    # The generated provider policy reads frontend archives from this fixed
    # bootstrap bucket. CDK renders its partition as a CloudFormation token,
    # unlike the literal partition used by the platform's own IAM statements.
    # Suppress this exact object-ARN finding only on that provider's policy.
    provider_policy = stack._bucket_deployment.handler_role.node.find_child("DefaultPolicy")
    NagSuppressions.add_resource_suppressions(
        provider_policy,
        [
            {
                "id": "AwsSolutions-IAM5",
                "reason": "BucketDeployment reads packaged archives in the fixed CDK bootstrap asset bucket; the object-key wildcard covers content-addressed assets and grants no access to other buckets.",
                "appliesTo": [
                    f"Resource::arn:<AWS::Partition>:s3:::cdk-hnb659fds-assets-{runtime_permissions.nag_account(stack)}-{runtime_permissions.nag_region(stack)}/*",
                    f"Resource::arn:aws:s3:::cdk-hnb659fds-assets-{runtime_permissions.nag_account(stack)}-{runtime_permissions.nag_region(stack)}/*",
                ],
            }
        ],
        apply_to_children=True,
    )


@jsii.implements(IAspect)
class ApplicationRoleControls:
    """Apply before role creation, including lazily created CDK helper roles."""

    def __init__(
        self,
        boundary_arn: str,
        deny_agent_execution: bool,
        operational_role_paths: set[str] | None = None,
        runtime_arn: str | None = None,
    ):
        self.boundary_arn = boundary_arn
        self.deny_agent_execution = deny_agent_execution
        self.generic_denied_roles: set[str] = set()
        self.operational_role_paths = operational_role_paths or set()
        self.runtime_arn = runtime_arn

    def visit(self, resource):
        if isinstance(resource, CfnResource) and resource.cfn_resource_type == "AWS::IAM::Role":
            resource.add_property_override("PermissionsBoundary", self.boundary_arn)
            resource.add_property_override("Path", role_path(self.boundary_arn))
        if not self.deny_agent_execution:
            return
        if (
            isinstance(resource, CfnResource)
            and not isinstance(resource, iam.CfnRole)
            and resource.cfn_resource_type == "AWS::IAM::Role"
        ):
            provider = resource.node.scope
            if (
                not isinstance(provider, CustomResourceProviderBase)
                or provider.node.id != "Custom::S3AutoDeleteObjectsCustomResourceProvider"
            ):
                raise ValueError("Unreviewed generic IAM role in rehearsal")
            if resource.node.addr not in self.generic_denied_roles:
                provider.add_to_role_policy(
                    {
                        "Effect": "Deny",
                        "Action": ["bedrock:*", "bedrock-agentcore:*"],
                        "Resource": "*",
                    }
                )
                self.generic_denied_roles.add(resource.node.addr)
        if isinstance(resource, iam.CfnRole):
            policies = resource.policies or []
            if any(
                policy.policy_name == "ambient-rehearsal-no-agent-execution" for policy in policies
            ):
                return
            resource.policies = [
                *policies,
                iam.CfnRole.PolicyProperty(
                    policy_name="ambient-rehearsal-no-agent-execution",
                    policy_document={
                        "Version": "2012-10-17",
                        "Statement": execution_denies(
                            self.runtime_arn
                            if resource.node.path in self.operational_role_paths
                            else None
                        ),
                    },
                ),
            ]


def apply_application_role_controls(stack, boundary_arn: str, deny_agent_execution: bool):
    config = getattr(stack, "config", None)
    operational = bool(config and config.enable_agent_features)
    selected = set()
    if operational and hasattr(stack, "chat_execution_function"):
        for name in ("chat_execution_function", "task_execution_function"):
            role = getattr(stack, name).role.node.default_child
            if not isinstance(role, iam.CfnRole):
                raise ValueError("Unreviewed operational execution role")
            selected.add(role.node.path)
    Aspects.of(stack).add(
        ApplicationRoleControls(
            boundary_arn,
            deny_agent_execution or operational,
            selected,
            config.agent_runtime_arn if operational else None,
        )
    )
