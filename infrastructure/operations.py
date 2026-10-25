# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Scheduler, operator outputs, and reviewed CDK security exceptions.

Builder functions receive the owning stack as their construct scope. This keeps
logical IDs stable while the orchestrator controls dependency ordering.
"""

from aws_cdk import CfnOutput, Duration
from aws_cdk import aws_events as events
from aws_cdk import aws_events_targets as targets
from aws_cdk import aws_ssm as ssm
from cdk_nag import NagSuppressions

from . import runtime_permissions


def create_scheduler_rule(stack):
    """Create CloudWatch Events rule for job scheduling"""
    rule = events.Rule(
        stack,
        f"{stack.config.stack_name}-SchedulerRule",
        schedule=events.Schedule.rate(Duration.minutes(1)),
        description="Trigger scheduler function every minute for job scheduling",
    )

    rule.add_target(targets.LambdaFunction(stack.scheduler_function))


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
                # over-broad grants added later. Regenerate this
                # list with `cdk synth` if resources are added,
                # renamed, or reordered.
                "id": "AwsSolutions-IAM5",
                "reason": "DynamoDB GSI grants (table + all indexes), S3 bucket-deployment/signal-processing actions scoped to specific buckets, and the CDK asset bucket used by BucketDeployment all require a trailing wildcard by construct design",
                "appliesTo": [
                    "Action::s3:Abort*",
                    "Action::s3:DeleteObject*",
                    "Action::s3:GetBucket*",
                    "Action::s3:GetObject*",
                    "Action::s3:List*",
                    "Resource::<reactstarterAgentRegistryTableBB07C774.Arn>/index/*",
                    "Resource::<reactstarterAmbientSignalsTableF850C89A.Arn>/index/*",
                    "Resource::<reactstarterChatExecutionFunction41221382.Arn>:*",
                    "Resource::<reactstarterChatThreadsTableDDAA57CD.Arn>/index/*",
                    "Resource::<reactstarterConversationStoreTable2E465338.Arn>/index/*",
                    "Resource::<reactstarterSignalUploadsBucket97B46C5E.Arn>/*",
                    "Resource::<reactstarterTaskRegistryTableB4A069AD.Arn>/index/*",
                    "Resource::<reactstarterWebsiteBucket50502CD9.Arn>/*",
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
