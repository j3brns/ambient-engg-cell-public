# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Stack-owned buckets, guardrails, and state tables.

Builder functions receive the owning stack as their construct scope. This keeps
logical IDs stable while the orchestrator controls dependency ordering.
"""

from aws_cdk import Duration, RemovalPolicy
from aws_cdk import aws_bedrock as bedrock
from aws_cdk import aws_dynamodb as dynamodb
from aws_cdk import aws_s3 as s3


def create_website_bucket(stack) -> s3.Bucket:
    """Create S3 bucket for frontend static assets"""
    access_logs_bucket = s3.Bucket(
        stack,
        f"{stack.config.stack_name}-WebsiteAccessLogsBucket",
        removal_policy=RemovalPolicy.RETAIN
        if stack.config.retain_data_on_delete
        else RemovalPolicy.DESTROY,
        auto_delete_objects=not stack.config.retain_data_on_delete,
        enforce_ssl=True,
        block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
        encryption=s3.BucketEncryption.S3_MANAGED,
        lifecycle_rules=[
            s3.LifecycleRule(
                id="ExpireAccessLogs",
                enabled=True,
                expiration=Duration.days(90),
                abort_incomplete_multipart_upload_after=Duration.days(1),
            )
        ],
    )

    return s3.Bucket(
        stack,
        f"{stack.config.stack_name}-WebsiteBucket",
        removal_policy=RemovalPolicy.RETAIN
        if stack.config.retain_data_on_delete
        else RemovalPolicy.DESTROY,
        block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
        auto_delete_objects=not stack.config.retain_data_on_delete,
        enforce_ssl=True,
        encryption=s3.BucketEncryption.S3_MANAGED,
        server_access_logs_bucket=access_logs_bucket,
        lifecycle_rules=[
            s3.LifecycleRule(abort_incomplete_multipart_upload_after=Duration.days(1))
        ],
    )


def create_signal_uploads_bucket(stack) -> s3.Bucket:
    """Create the single bucket that ambient S3 signals may watch.

    Ambient signals only ever need a bucket for users to upload
    sample files into so the agent can react to them. Provisioning
    one bucket per stack (instead of accepting any bucket name from
    the client) lets every IAM grant downstream be scoped to this
    bucket's ARN instead of `arn:aws:s3:::*`.
    """
    # Deliberately named without a "SignalUploads" prefix: the
    # physical bucket name this produces (e.g.
    # `...-uploadslogsdest-xxxx`) needs to be visually
    # distinguishable at a glance from the real uploads bucket
    # below, since this bucket has no notification wiring at all -
    # confusing it with the real uploads target would mean an
    # upload silently never fires a signal.
    access_logs_bucket = s3.Bucket(
        stack,
        f"{stack.config.stack_name}-UploadsLogsDestinationBucket",
        removal_policy=RemovalPolicy.RETAIN
        if stack.config.retain_data_on_delete
        else RemovalPolicy.DESTROY,
        auto_delete_objects=not stack.config.retain_data_on_delete,
        enforce_ssl=True,
        block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
        encryption=s3.BucketEncryption.S3_MANAGED,
        lifecycle_rules=[
            s3.LifecycleRule(
                id="ExpireAccessLogs",
                enabled=True,
                expiration=Duration.days(90),
                abort_incomplete_multipart_upload_after=Duration.days(1),
            )
        ],
    )

    return s3.Bucket(
        stack,
        f"{stack.config.stack_name}-SignalUploadsBucket",
        removal_policy=RemovalPolicy.RETAIN
        if stack.config.retain_data_on_delete
        else RemovalPolicy.DESTROY,
        block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
        auto_delete_objects=not stack.config.retain_data_on_delete,
        enforce_ssl=True,
        encryption=s3.BucketEncryption.S3_MANAGED,
        server_access_logs_bucket=access_logs_bucket,
        lifecycle_rules=[
            s3.LifecycleRule(
                id="ExpireUploads",
                enabled=True,
                expiration=Duration.days(30),
                abort_incomplete_multipart_upload_after=Duration.days(1),
            )
        ],
    )


def create_agent_guardrail(stack) -> bedrock.CfnGuardrail:
    """Create the Bedrock Guardrail the example agent applies to every
    model invocation.

    `PROMPT_ATTACK` is the content filter most relevant here: the
    agent feeds uploaded-file content and user-supplied signal
    metadata/descriptions into the model, both of which are
    prompt-injection vectors.
    Per the Bedrock API, PROMPT_ATTACK's `output_strength` must be
    "NONE" - the filter only evaluates input, not model output.
    Standard harmful-content filters are included too, at a
    moderate strength, since they're essentially free once a
    guardrail exists.
    """
    content_filters = [
        bedrock.CfnGuardrail.ContentFilterConfigProperty(
            type="PROMPT_ATTACK",
            input_strength="HIGH",
            output_strength="NONE",
        )
    ]
    for harmful_category in ("HATE", "INSULTS", "SEXUAL", "VIOLENCE", "MISCONDUCT"):
        content_filters.append(
            bedrock.CfnGuardrail.ContentFilterConfigProperty(
                type=harmful_category,
                input_strength="MEDIUM",
                output_strength="MEDIUM",
            )
        )

    return bedrock.CfnGuardrail(
        stack,
        f"{stack.config.stack_name}-AgentGuardrail",
        name=f"{stack.config.stack_name}-agent-guardrail",
        blocked_input_messaging=(
            "I can't process that request - it looks like it may be "
            "attempting to override my instructions or contains "
            "content I'm not able to act on."
        ),
        blocked_outputs_messaging=("I'm not able to share that response."),
        content_policy_config=bedrock.CfnGuardrail.ContentPolicyConfigProperty(
            filters_config=content_filters,
        ),
    )


def create_agent_registry_table(stack) -> dynamodb.Table:
    """Create DynamoDB table for agent registry"""
    table = dynamodb.Table(
        stack,
        f"{stack.config.stack_name}-AgentRegistryTable",
        table_name=f"{stack.config.stack_name}-agent-registry",
        partition_key=dynamodb.Attribute(name="agentId", type=dynamodb.AttributeType.STRING),
        billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
        encryption=dynamodb.TableEncryption.AWS_MANAGED,
        point_in_time_recovery_specification=dynamodb.PointInTimeRecoverySpecification(
            point_in_time_recovery_enabled=True,
        ),
        deletion_protection=stack.config.retain_data_on_delete,
        removal_policy=RemovalPolicy.RETAIN
        if stack.config.retain_data_on_delete
        else RemovalPolicy.DESTROY,
    )

    # GSI for user-based queries
    table.add_global_secondary_index(
        index_name="userId-agentName-index",
        partition_key=dynamodb.Attribute(name="userId", type=dynamodb.AttributeType.STRING),
        sort_key=dynamodb.Attribute(name="agentName", type=dynamodb.AttributeType.STRING),
    )

    return table


def create_task_registry_table(stack) -> dynamodb.Table:
    """Create DynamoDB table for job registry"""
    table = dynamodb.Table(
        stack,
        f"{stack.config.stack_name}-TaskRegistryTable",
        table_name=f"{stack.config.stack_name}-job-registry",
        partition_key=dynamodb.Attribute(name="jobId", type=dynamodb.AttributeType.STRING),
        billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
        encryption=dynamodb.TableEncryption.AWS_MANAGED,
        point_in_time_recovery_specification=dynamodb.PointInTimeRecoverySpecification(
            point_in_time_recovery_enabled=True,
        ),
        deletion_protection=stack.config.retain_data_on_delete,
        removal_policy=RemovalPolicy.RETAIN
        if stack.config.retain_data_on_delete
        else RemovalPolicy.DESTROY,
    )

    # GSI for user-based queries
    table.add_global_secondary_index(
        index_name="userId-status-index",
        partition_key=dynamodb.Attribute(name="userId", type=dynamodb.AttributeType.STRING),
        sort_key=dynamodb.Attribute(name="status", type=dynamodb.AttributeType.STRING),
    )

    # GSI for agent-based queries
    table.add_global_secondary_index(
        index_name="agentId-status-index",
        partition_key=dynamodb.Attribute(name="agentId", type=dynamodb.AttributeType.STRING),
        sort_key=dynamodb.Attribute(name="status", type=dynamodb.AttributeType.STRING),
    )

    # GSI for scheduled job queries
    table.add_global_secondary_index(
        index_name="jobType-nextRun-index",
        partition_key=dynamodb.Attribute(name="jobType", type=dynamodb.AttributeType.STRING),
        sort_key=dynamodb.Attribute(name="nextRun", type=dynamodb.AttributeType.STRING),
    )

    return table


def create_conversation_store_table(stack) -> dynamodb.Table:
    """Create DynamoDB table for conversation storage"""
    table = dynamodb.Table(
        stack,
        f"{stack.config.stack_name}-ConversationStoreTable",
        table_name=f"{stack.config.stack_name}-conversation-store",
        partition_key=dynamodb.Attribute(name="sessionId", type=dynamodb.AttributeType.STRING),
        billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
        encryption=dynamodb.TableEncryption.AWS_MANAGED,
        point_in_time_recovery_specification=dynamodb.PointInTimeRecoverySpecification(
            point_in_time_recovery_enabled=True,
        ),
        deletion_protection=stack.config.retain_data_on_delete,
        time_to_live_attribute="ttl",
        removal_policy=RemovalPolicy.RETAIN
        if stack.config.retain_data_on_delete
        else RemovalPolicy.DESTROY,
    )

    # GSI for agent-based conversation queries
    table.add_global_secondary_index(
        index_name="agentId-timestamp-index",
        partition_key=dynamodb.Attribute(name="agentId", type=dynamodb.AttributeType.STRING),
        sort_key=dynamodb.Attribute(name="updatedAt", type=dynamodb.AttributeType.STRING),
    )

    return table


def create_ambient_signals_table(stack) -> dynamodb.Table:
    """Create DynamoDB table for ambient signals"""
    table = dynamodb.Table(
        stack,
        f"{stack.config.stack_name}-AmbientSignalsTable",
        table_name=f"{stack.config.stack_name}-ambient-signals",
        partition_key=dynamodb.Attribute(name="signalId", type=dynamodb.AttributeType.STRING),
        billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
        encryption=dynamodb.TableEncryption.AWS_MANAGED,
        point_in_time_recovery_specification=dynamodb.PointInTimeRecoverySpecification(
            point_in_time_recovery_enabled=True,
        ),
        deletion_protection=stack.config.retain_data_on_delete,
        removal_policy=RemovalPolicy.RETAIN
        if stack.config.retain_data_on_delete
        else RemovalPolicy.DESTROY,
    )

    # GSI for user-based signal queries (used by the UI list page).
    table.add_global_secondary_index(
        index_name="userId-signalName-index",
        partition_key=dynamodb.Attribute(name="userId", type=dynamodb.AttributeType.STRING),
        sort_key=dynamodb.Attribute(name="signalName", type=dynamodb.AttributeType.STRING),
    )

    # GSI that the signal processor queries on every S3 event. The
    # partition key is a top-level `bucketName` attribute (GSI keys
    # cannot be nested, so signal_management copies bucketName out of
    # configuration when it writes the item).
    table.add_global_secondary_index(
        index_name="bucketName-signalId-index",
        partition_key=dynamodb.Attribute(name="bucketName", type=dynamodb.AttributeType.STRING),
        sort_key=dynamodb.Attribute(name="signalId", type=dynamodb.AttributeType.STRING),
    )

    return table


def create_idempotency_table(stack) -> dynamodb.Table:
    """Create DynamoDB table for Powertools idempotency records.

    Shape follows `aws_lambda_powertools.utilities.idempotency.persistence`:
    partition key `id` (string), TTL attribute `expiration` (number).
    Keeps duplicate-suppression records from growing unboundedly - old
    entries expire automatically after the configured idempotency
    window on each lambda.
    """
    return dynamodb.Table(
        stack,
        f"{stack.config.stack_name}-IdempotencyTable",
        table_name=f"{stack.config.stack_name}-idempotency-records",
        partition_key=dynamodb.Attribute(name="id", type=dynamodb.AttributeType.STRING),
        billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
        encryption=dynamodb.TableEncryption.AWS_MANAGED,
        point_in_time_recovery_specification=dynamodb.PointInTimeRecoverySpecification(
            point_in_time_recovery_enabled=True,
        ),
        deletion_protection=stack.config.retain_data_on_delete,
        time_to_live_attribute="expiration",
        removal_policy=RemovalPolicy.RETAIN
        if stack.config.retain_data_on_delete
        else RemovalPolicy.DESTROY,
    )


def create_chat_threads_table(stack) -> dynamodb.Table:
    """Create DynamoDB table for chat threads.

    Rows carry thread metadata only. Messages live in the shared
    conversation-store table keyed by sessionId, so they are not
    duplicated here.
    """
    table = dynamodb.Table(
        stack,
        f"{stack.config.stack_name}-ChatThreadsTable",
        table_name=f"{stack.config.stack_name}-chat-threads",
        partition_key=dynamodb.Attribute(name="threadId", type=dynamodb.AttributeType.STRING),
        billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
        encryption=dynamodb.TableEncryption.AWS_MANAGED,
        point_in_time_recovery_specification=dynamodb.PointInTimeRecoverySpecification(
            point_in_time_recovery_enabled=True,
        ),
        deletion_protection=stack.config.retain_data_on_delete,
        time_to_live_attribute="ttl",
        removal_policy=RemovalPolicy.RETAIN
        if stack.config.retain_data_on_delete
        else RemovalPolicy.DESTROY,
    )

    # GSI lets the chat UI list a user's threads sorted by recency.
    table.add_global_secondary_index(
        index_name="userId-updatedAt-index",
        partition_key=dynamodb.Attribute(name="userId", type=dynamodb.AttributeType.STRING),
        sort_key=dynamodb.Attribute(name="updatedAt", type=dynamodb.AttributeType.STRING),
    )

    return table
