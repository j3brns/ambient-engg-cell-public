# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Agent registry and durable job Lambda construction.

Builder functions receive the owning stack as their construct scope. This keeps
logical IDs stable while the orchestrator controls dependency ordering.
"""

from aws_cdk import Duration
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as _lambda
from aws_cdk import aws_lambda_event_sources as lambda_event_sources

from . import operations, runtime_permissions
from .assets import lambda_source_code


def create_agent_management_function(stack) -> _lambda.Function:
    """Create Lambda function for agent management"""
    lambda_role = iam.Role(
        stack,
        f"{stack.config.stack_name}-AgentManagementRole",
        assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
        managed_policies=[
            iam.ManagedPolicy.from_aws_managed_policy_name(
                "service-role/AWSLambdaBasicExecutionRole"
            ),
        ],
    )

    # Grant DynamoDB permissions
    stack.agent_registry_table.grant_read_write_data(lambda_role)

    # Grant Bedrock permissions for agent testing
    lambda_role.add_to_policy(
        iam.PolicyStatement(
            effect=iam.Effect.ALLOW,
            actions=[
                "bedrock:InvokeAgent",
                "bedrock:GetAgent",
                "bedrock:GetAgentAlias",
            ],
            resources=[
                f"arn:aws:bedrock:{stack.region}:{stack.account}:agent/*",
                f"arn:aws:bedrock:{stack.region}:{stack.account}:agent-alias/*/*",
            ],
        )
    )

    function = _lambda.Function(
        stack,
        f"{stack.config.stack_name}-AgentManagementFunction",
        function_name=f"{stack.config.stack_name}-agent-management",
        runtime=_lambda.Runtime.PYTHON_3_13,
        handler="ambient_cell.platform.agent_management.handler",
        code=lambda_source_code(),
        # Two weeks is enough for debugging without letting each of
        # this stack's 9 Lambda log groups grow forever.
        log_group=operations.application_log_group(stack, "agent-management"),
        timeout=Duration.seconds(30),
        memory_size=256,
        role=lambda_role,
        layers=[stack.powertools_layer],
        environment={
            "AGENT_REGISTRY_TABLE": stack.agent_registry_table.table_name,
            "REGION": stack.region,
        },
    )

    return function


def create_task_management_function(stack) -> _lambda.Function:
    """Create Lambda function for job management"""
    lambda_role = iam.Role(
        stack,
        f"{stack.config.stack_name}-TaskManagementRole",
        assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
        managed_policies=[
            iam.ManagedPolicy.from_aws_managed_policy_name(
                "service-role/AWSLambdaBasicExecutionRole"
            ),
        ],
    )

    # Grant DynamoDB permissions
    stack.task_registry_table.grant_read_write_data(lambda_role)
    stack.agent_registry_table.grant_read_data(lambda_role)

    function = _lambda.Function(
        stack,
        f"{stack.config.stack_name}-TaskManagementFunction",
        function_name=f"{stack.config.stack_name}-job-management",
        runtime=_lambda.Runtime.PYTHON_3_13,
        handler="ambient_cell.platform.job_management.handler",
        code=lambda_source_code(),
        log_group=operations.application_log_group(stack, "job-management"),
        timeout=Duration.seconds(30),
        memory_size=256,
        role=lambda_role,
        layers=[stack.powertools_layer],
        environment={
            "TASK_REGISTRY_TABLE": stack.task_registry_table.table_name,
            "AGENT_REGISTRY_TABLE": stack.agent_registry_table.table_name,
            "REGION": stack.region,
        },
    )

    return function


def create_task_execution_function(stack) -> _lambda.Function:
    """Create Lambda function for job execution"""
    lambda_role = iam.Role(
        stack,
        f"{stack.config.stack_name}-TaskExecutionRole",
        assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
        managed_policies=[
            iam.ManagedPolicy.from_aws_managed_policy_name(
                "service-role/AWSLambdaBasicExecutionRole"
            ),
        ],
    )

    # Grant DynamoDB permissions
    stack.task_registry_table.grant_read_write_data(lambda_role)
    stack.conversation_store_table.grant_read_write_data(lambda_role)
    stack.agent_registry_table.grant_read_data(lambda_role)

    # Grant Bedrock permissions for agent invocation (including Agent Core)
    lambda_role.add_to_policy(
        iam.PolicyStatement(
            effect=iam.Effect.ALLOW,
            actions=[
                "bedrock:InvokeAgent",
                "bedrock:InvokeModel",
                "bedrock:GetAgent",
                "bedrock:GetAgentAlias",
            ],
            resources=[
                f"arn:aws:bedrock:{stack.region}:{stack.account}:agent/*",
                f"arn:aws:bedrock:{stack.region}:{stack.account}:agent-alias/*/*",
                f"arn:aws:bedrock:{stack.region}::foundation-model/anthropic.claude-*",
                f"arn:aws:bedrock:{stack.region}::foundation-model/us.anthropic.claude-*",
                # Scoped to cross-region inference profiles whose
                # profile id itself starts with the Claude model
                # prefix (e.g. `us.anthropic.claude-*`) rather than
                # `inference-profile/*`, which would let this role
                # invoke a profile fronting any model regardless of
                # the "Claude models only" intent.
                f"arn:aws:bedrock:{stack.region}:{stack.account}:inference-profile/us.anthropic.claude-*",
            ],
        )
    )

    # Grant Bedrock Agent Core permissions.
    # The agent registry stores full ARNs from whatever region the user
    # deployed the AgentCore runtime in (e.g., us-east-1), which may
    # differ from this stack's region. Scoped to an explicit region
    # allowlist (this stack's own region, plus `allowed_agent_regions`
    # from config.yml) rather than a bare `*`, so registering an agent
    # in another region doesn't grant InvokeAgentRuntime against every
    # AWS region. InvokeAgentRuntime authorizes against both the
    # runtime resource and the runtime-endpoint resource, so both
    # patterns are granted for each allowed region.
    lambda_role.add_to_policy(
        iam.PolicyStatement(
            effect=iam.Effect.ALLOW,
            actions=[
                "bedrock-agentcore:InvokeAgentRuntime",
            ],
            resources=runtime_permissions.execution_runtime_resources(stack),
            conditions=runtime_permissions.execution_runtime_conditions(stack, "job_execution"),
        )
    )

    # Grant the worker Lambda permission to consume job-execution
    # messages from the queue.
    stack.job_execution_queue.grant_consume_messages(lambda_role)

    # Idempotency: lets the API path suppress duplicate enqueues for
    # the same (jobId, humanResponse) within a short window.
    stack.idempotency_table.grant_read_write_data(lambda_role)

    function = _lambda.Function(
        stack,
        f"{stack.config.stack_name}-TaskExecutionFunction",
        function_name=f"{stack.config.stack_name}-job-execution",
        runtime=_lambda.Runtime.PYTHON_3_13,
        handler="ambient_cell.platform.job_execution.handler",
        code=lambda_source_code(),
        log_group=operations.application_log_group(stack, "job-execution"),
        timeout=Duration.minutes(15),
        memory_size=512,
        role=lambda_role,
        layers=[stack.powertools_layer],
        environment={
            "TASK_REGISTRY_TABLE": stack.task_registry_table.table_name,
            "CONVERSATION_STORE_TABLE": stack.conversation_store_table.table_name,
            "AGENT_REGISTRY_TABLE": stack.agent_registry_table.table_name,
            "JOB_EXECUTION_QUEUE_URL": stack.job_execution_queue.queue_url,
            "IDEMPOTENCY_TABLE": stack.idempotency_table.table_name,
            "REGION": stack.region,
        },
        # Infrastructure-only rehearsals cannot execute jobs or reserve account capacity.
        # Normal deployments retain the existing concurrent model-invocation cap.
        reserved_concurrent_executions=(
            0
            if stack.config.disable_agent_execution
            else None
            if stack.config.enable_agent_features
            else 20
        ),
    )

    # Wire SQS as an event source for the same Lambda. API Gateway
    # invocations still land here through the regular event path; SQS
    # records are handled alongside via the Records envelope.
    function.add_event_source(
        lambda_event_sources.SqsEventSource(
            stack.job_execution_queue,
            batch_size=1,
            report_batch_item_failures=True,
            enabled=False if stack.config.disable_agent_execution else None,
            max_concurrency=2 if stack.config.enable_agent_features else None,
        )
    )

    # Allow the API-side of this Lambda to enqueue new work.
    stack.job_execution_queue.grant_send_messages(lambda_role)

    return function


def create_scheduler_function(stack) -> _lambda.Function:
    """Create Lambda function for job scheduling"""
    lambda_role = iam.Role(
        stack,
        f"{stack.config.stack_name}-SchedulerRole",
        assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
        managed_policies=[
            iam.ManagedPolicy.from_aws_managed_policy_name(
                "service-role/AWSLambdaBasicExecutionRole"
            ),
        ],
    )

    # Grant DynamoDB permissions
    stack.task_registry_table.grant_read_write_data(lambda_role)

    function = _lambda.Function(
        stack,
        f"{stack.config.stack_name}-SchedulerFunction",
        function_name=f"{stack.config.stack_name}-scheduler",
        runtime=_lambda.Runtime.PYTHON_3_13,
        handler="ambient_cell.platform.scheduler.handler",
        code=lambda_source_code(),
        log_group=operations.application_log_group(stack, "scheduler"),
        timeout=Duration.minutes(5),
        memory_size=256,
        role=lambda_role,
        layers=[stack.powertools_layer],
        environment={
            "TASK_REGISTRY_TABLE": stack.task_registry_table.table_name,
            "JOB_EXECUTION_QUEUE_URL": stack.job_execution_queue.queue_url,
            "REGION": stack.region,
        },
        dead_letter_queue_enabled=True,
        dead_letter_queue=stack.async_invoke_dlq,
    )

    # Scheduler enqueues into the job-execution queue instead of
    # directly invoking the executor Lambda.
    stack.job_execution_queue.grant_send_messages(lambda_role)

    return function


def create_conversation_management_function(stack) -> _lambda.Function:
    """Create Lambda function for conversation management"""
    lambda_role = iam.Role(
        stack,
        f"{stack.config.stack_name}-ConversationManagementRole",
        assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
        managed_policies=[
            iam.ManagedPolicy.from_aws_managed_policy_name(
                "service-role/AWSLambdaBasicExecutionRole"
            ),
        ],
    )

    # Grant DynamoDB permissions. Conversation access is authorized by
    # verifying ownership against either the jobs table (classic job flow)
    # or the chat-threads table (standalone chat flow), so we need read
    # access to both.
    stack.conversation_store_table.grant_read_write_data(lambda_role)
    stack.agent_registry_table.grant_read_data(lambda_role)
    stack.task_registry_table.grant_read_data(lambda_role)
    stack.chat_threads_table.grant_read_data(lambda_role)

    function = _lambda.Function(
        stack,
        f"{stack.config.stack_name}-ConversationManagementFunction",
        function_name=f"{stack.config.stack_name}-conversation-management",
        runtime=_lambda.Runtime.PYTHON_3_13,
        handler="ambient_cell.platform.conversation_management.handler",
        code=lambda_source_code(),
        log_group=operations.application_log_group(stack, "conversation-management"),
        timeout=Duration.seconds(30),
        memory_size=256,
        role=lambda_role,
        layers=[stack.powertools_layer],
        environment={
            "CONVERSATION_STORE_TABLE": stack.conversation_store_table.table_name,
            "AGENT_REGISTRY_TABLE": stack.agent_registry_table.table_name,
            "TASK_REGISTRY_TABLE": stack.task_registry_table.table_name,
            "CHAT_THREADS_TABLE": stack.chat_threads_table.table_name,
            "REGION": stack.region,
        },
    )

    return function
