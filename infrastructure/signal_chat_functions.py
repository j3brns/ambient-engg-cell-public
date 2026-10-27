# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Signal ingestion and human conversation Lambda construction.

Builder functions receive the owning stack as their construct scope. This keeps
logical IDs stable while the orchestrator controls dependency ordering.
"""

from aws_cdk import Duration
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as _lambda

from . import operations, runtime_permissions
from .assets import lambda_source_code


def create_signal_management_function(stack) -> _lambda.Function:
    """Create Lambda function for signal management"""
    lambda_role = iam.Role(
        stack,
        f"{stack.config.stack_name}-SignalManagementRole",
        assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
        managed_policies=[
            iam.ManagedPolicy.from_aws_managed_policy_name(
                "service-role/AWSLambdaBasicExecutionRole"
            ),
        ],
    )

    # Grant DynamoDB permissions
    stack.ambient_signals_table.grant_read_write_data(lambda_role)
    stack.agent_registry_table.grant_read_data(lambda_role)

    # Grant S3 permissions for managing bucket notifications, scoped
    # to the stack-owned signal-uploads bucket only. Signals cannot
    # be attached to arbitrary buckets (see create_signal's
    # bucket-name allowlist check), so this grant does not need to
    # be account-wide.
    lambda_role.add_to_policy(
        iam.PolicyStatement(
            effect=iam.Effect.ALLOW,
            actions=[
                "s3:GetBucketLocation",
                "s3:GetBucketNotification",
                "s3:PutBucketNotification",
            ],
            resources=[stack.signal_uploads_bucket.bucket_arn],
        )
    )

    # Grant Lambda permissions to add/remove permissions for S3 invocation
    lambda_role.add_to_policy(
        iam.PolicyStatement(
            effect=iam.Effect.ALLOW,
            actions=[
                "lambda:AddPermission",
                "lambda:RemovePermission",
                "lambda:GetPolicy",
            ],
            resources=[
                f"arn:aws:lambda:{stack.region}:{stack.account}:function:"
                f"{stack.config.stack_name}-signal-processor"
            ],
        )
    )

    function = _lambda.Function(
        stack,
        f"{stack.config.stack_name}-SignalManagementFunction",
        function_name=f"{stack.config.stack_name}-signal-management",
        runtime=_lambda.Runtime.PYTHON_3_13,
        handler="ambient_cell.platform.signal_management.handler",
        code=lambda_source_code(),
        log_group=operations.application_log_group(stack, "signal-management"),
        timeout=Duration.seconds(30),
        memory_size=256,
        role=lambda_role,
        layers=[stack.powertools_layer],
        environment={
            "AMBIENT_SIGNALS_TABLE": stack.ambient_signals_table.table_name,
            "AGENT_REGISTRY_TABLE": stack.agent_registry_table.table_name,
            "SIGNAL_PROCESSOR_FUNCTION_NAME": f"{stack.config.stack_name}-signal-processor",
            "ALLOWED_SIGNAL_BUCKET": stack.signal_uploads_bucket.bucket_name,
            "REGION": stack.region,
        },
    )

    return function


def create_signal_processor_function(stack) -> _lambda.Function:
    """Create Lambda function for processing ambient signals"""
    lambda_role = iam.Role(
        stack,
        f"{stack.config.stack_name}-SignalProcessorRole",
        assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
        managed_policies=[
            iam.ManagedPolicy.from_aws_managed_policy_name(
                "service-role/AWSLambdaBasicExecutionRole"
            ),
        ],
    )

    # Grant DynamoDB permissions
    stack.ambient_signals_table.grant_read_write_data(lambda_role)
    stack.task_registry_table.grant_read_write_data(lambda_role)

    # Idempotency: suppress duplicate S3 event deliveries by
    # (signalId, bucket, key, eventName, eTag).
    stack.idempotency_table.grant_read_write_data(lambda_role)

    # Allow the signal processor to enqueue work onto the job
    # execution queue for signals configured with autoExecute=true.
    # Signals that leave autoExecute at its default (False) never
    # hit this path, so the grant is cheap insurance for the
    # auto-execute feature.
    stack.job_execution_queue.grant_send_messages(lambda_role)

    # Grant S3 read permissions to access uploaded files, scoped to
    # the stack-owned signal-uploads bucket only. Signals cannot
    # point at arbitrary buckets, so this Lambda never needs to
    # read outside of it.
    lambda_role.add_to_policy(
        iam.PolicyStatement(
            effect=iam.Effect.ALLOW,
            actions=[
                "s3:GetObject",
                "s3:GetObjectVersion",
            ],
            resources=[f"{stack.signal_uploads_bucket.bucket_arn}/*"],
        )
    )

    function = _lambda.Function(
        stack,
        f"{stack.config.stack_name}-SignalProcessorFunction",
        function_name=f"{stack.config.stack_name}-signal-processor",
        runtime=_lambda.Runtime.PYTHON_3_13,
        handler="ambient_cell.platform.signal_processor.handler",
        code=lambda_source_code(),
        log_group=operations.application_log_group(stack, "signal-processor"),
        timeout=Duration.seconds(60),
        memory_size=256,
        role=lambda_role,
        layers=[stack.powertools_layer],
        environment={
            "AMBIENT_SIGNALS_TABLE": stack.ambient_signals_table.table_name,
            "TASK_REGISTRY_TABLE": stack.task_registry_table.table_name,
            "IDEMPOTENCY_TABLE": stack.idempotency_table.table_name,
            "JOB_EXECUTION_QUEUE_URL": stack.job_execution_queue.queue_url,
            "REGION": stack.region,
        },
        dead_letter_queue_enabled=True,
        dead_letter_queue=stack.async_invoke_dlq,
    )

    # Note: S3 bucket notification permissions are added dynamically by signal_management
    # when signals are created/updated, using the statement ID pattern:
    # s3-invoke-signal-{signalId}

    return function


def create_chat_execution_function(stack) -> _lambda.Function:
    """Create Lambda that performs the actual AgentCore call for a chat turn."""
    lambda_role = iam.Role(
        stack,
        f"{stack.config.stack_name}-ChatExecutionRole",
        assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
        managed_policies=[
            iam.ManagedPolicy.from_aws_managed_policy_name(
                "service-role/AWSLambdaBasicExecutionRole"
            ),
        ],
    )

    stack.chat_threads_table.grant_read_write_data(lambda_role)
    stack.conversation_store_table.grant_read_write_data(lambda_role)
    stack.agent_registry_table.grant_read_data(lambda_role)

    # Same region-allowlisted policy as the job executor so chat can
    # invoke AgentCore runtimes registered in this stack's region or
    # any additional region listed in `allowed_agent_regions`.
    lambda_role.add_to_policy(
        iam.PolicyStatement(
            effect=iam.Effect.ALLOW,
            actions=["bedrock-agentcore:InvokeAgentRuntime"],
            resources=runtime_permissions.execution_runtime_resources(stack),
            conditions=runtime_permissions.execution_runtime_conditions(stack, "chat_execution"),
        )
    )

    function = _lambda.Function(
        stack,
        f"{stack.config.stack_name}-ChatExecutionFunction",
        function_name=f"{stack.config.stack_name}-chat-execution",
        runtime=_lambda.Runtime.PYTHON_3_13,
        handler="ambient_cell.platform.chat_execution.handler",
        code=lambda_source_code(),
        log_group=operations.application_log_group(stack, "chat-execution"),
        timeout=Duration.minutes(10),
        memory_size=512,
        role=lambda_role,
        layers=[stack.powertools_layer],
        environment={
            "CHAT_THREADS_TABLE": stack.chat_threads_table.table_name,
            "CONVERSATION_STORE_TABLE": stack.conversation_store_table.table_name,
            "AGENT_REGISTRY_TABLE": stack.agent_registry_table.table_name,
            "REGION": stack.region,
        },
        dead_letter_queue_enabled=True,
        dead_letter_queue=stack.async_invoke_dlq,
    )

    return function


def create_chat_management_function(stack) -> _lambda.Function:
    """Create the Lambda that handles /chats CRUD + message POSTs."""
    lambda_role = iam.Role(
        stack,
        f"{stack.config.stack_name}-ChatManagementRole",
        assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
        managed_policies=[
            iam.ManagedPolicy.from_aws_managed_policy_name(
                "service-role/AWSLambdaBasicExecutionRole"
            ),
        ],
    )

    stack.chat_threads_table.grant_read_write_data(lambda_role)
    stack.conversation_store_table.grant_read_write_data(lambda_role)
    stack.agent_registry_table.grant_read_data(lambda_role)

    # Allow async-invoking the chat executor for message turns.
    stack.chat_execution_function.grant_invoke(lambda_role)

    function = _lambda.Function(
        stack,
        f"{stack.config.stack_name}-ChatManagementFunction",
        function_name=f"{stack.config.stack_name}-chat-management",
        runtime=_lambda.Runtime.PYTHON_3_13,
        handler="ambient_cell.platform.chat_management.handler",
        code=lambda_source_code(),
        log_group=operations.application_log_group(stack, "chat-management"),
        timeout=Duration.seconds(30),
        memory_size=256,
        role=lambda_role,
        layers=[stack.powertools_layer],
        environment={
            "CHAT_THREADS_TABLE": stack.chat_threads_table.table_name,
            "CONVERSATION_STORE_TABLE": stack.conversation_store_table.table_name,
            "AGENT_REGISTRY_TABLE": stack.agent_registry_table.table_name,
            "CHAT_EXECUTION_FUNCTION_NAME": stack.chat_execution_function.function_name,
            "REGION": stack.region,
        },
        dead_letter_queue_enabled=True,
        dead_letter_queue=stack.async_invoke_dlq,
    )

    return function
