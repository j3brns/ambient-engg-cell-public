# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

from aws_cdk import Duration, RemovalPolicy, Stack
from aws_cdk import aws_bedrock as bedrock
from aws_cdk import aws_lambda as _lambda
from aws_cdk import aws_logs as logs
from aws_cdk import aws_sqs as sqs
from aws_cdk.custom_resources import CustomResourceConfig
from constructs import Construct

from . import api, frontend, job_functions, operations, signal_chat_functions, storage
from .config import AppConfig


class MultiAgentStack(Stack):
    """
    Multi-Agent Platform Stack

    This stack creates the infrastructure for managing multiple Bedrock Agent Core agents:
    - Agent registry for storing agent configurations
    - Job management system with scheduling capabilities
    - Conversation continuity for agents that support human interruption
    - API endpoints for agent and job management
    """

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        app_config: AppConfig,
        user_pool=None,
        user_pool_client=None,
        identity_pool=None,
        alerts_topic=None,
        **kwargs,
    ) -> None:
        self.description = "Multi-Agent Platform Infrastructure (uksb-s13m8r6xhz)"
        super().__init__(scope, construct_id, description=self.description, **kwargs)

        custom_logs = CustomResourceConfig.of(self)
        custom_logs.add_log_retention_lifetime(logs.RetentionDays.TWO_WEEKS)
        custom_logs.add_removal_policy(
            RemovalPolicy.RETAIN if app_config.retain_data_on_delete else RemovalPolicy.DESTROY
        )
        self.config = app_config
        self.user_pool = user_pool
        self.user_pool_client = user_pool_client
        self.identity_pool = identity_pool
        self.alerts_topic = alerts_topic

        # Create S3 website bucket
        self.website_bucket = storage.create_website_bucket(self)

        # Create the stack-owned bucket that ambient signals (S3 file-
        # upload triggers) are allowed to watch. Signals can only point
        # at this bucket (never an arbitrary caller-supplied bucket
        # name), and the signal management/processor roles' S3
        # permissions are scoped to match - so attaching a signal never
        # grants a Lambda invoke permission + notification config
        # against a bucket outside the platform's control.
        self.signal_uploads_bucket = storage.create_signal_uploads_bucket(self)

        # Bedrock Guardrail applied by the example agent to every model
        # invocation. Filters prompt-attack/jailbreak attempts (the
        # primary risk from feeding untrusted uploaded-file content and
        # user-supplied signal metadata into the model) plus standard
        # harmful-content categories. The agent runs outside this CDK
        # stack (deployed separately via the AgentCore CLI), so the
        # guardrail's id/version are surfaced as stack outputs for the
        # agent operator to copy into `agent/config.yaml`.
        self.agent_guardrail = storage.create_agent_guardrail(self)
        # A published version (rather than DRAFT) is required to pass
        # `guardrailVersion` to `ChatBedrock`/`invoke_model`.
        self.agent_guardrail_version = bedrock.CfnGuardrailVersion(
            self,
            f"{self.config.stack_name}-AgentGuardrailVersion",
            guardrail_identifier=self.agent_guardrail.attr_guardrail_id,
            description="Published version for the example agent to reference.",
        )

        # Create DynamoDB tables
        self.agent_registry_table = storage.create_agent_registry_table(self)
        self.task_registry_table = storage.create_task_registry_table(self)
        self.conversation_store_table = storage.create_conversation_store_table(self)
        self.ambient_signals_table = storage.create_ambient_signals_table(self)
        self.chat_threads_table = storage.create_chat_threads_table(self)
        self.idempotency_table = storage.create_idempotency_table(self)

        # Create Lambda Powertools layer reference
        self.powertools_layer = _lambda.LayerVersion.from_layer_version_arn(
            self,
            "PowertoolsLayer",
            f"arn:aws:lambda:{self.region}:017000801446:layer:AWSLambdaPowertoolsPythonV3-python313-x86_64:7",
        )

        # Create SQS queue + DLQ that decouples job execution from the
        # synchronous API Gateway call. The API handler enqueues, the
        # worker Lambda drains.
        # `enforce_ssl=True` attaches a queue policy that denies any
        # request not using TLS (the aws:SecureTransport condition),
        # satisfying AwsSolutions-SQS4.
        self.job_execution_dlq = sqs.Queue(
            self,
            f"{self.config.stack_name}-JobExecutionDLQ",
            queue_name=f"{self.config.stack_name}-job-execution-dlq",
            retention_period=Duration.days(14),
            encryption=sqs.QueueEncryption.SQS_MANAGED,
            enforce_ssl=True,
        )
        self.job_execution_queue = sqs.Queue(
            self,
            f"{self.config.stack_name}-JobExecutionQueue",
            queue_name=f"{self.config.stack_name}-job-execution-queue",
            # Must exceed the worker Lambda timeout; AgentCore runs can
            # legitimately take up to 10 minutes.
            visibility_timeout=Duration.minutes(15),
            encryption=sqs.QueueEncryption.SQS_MANAGED,
            enforce_ssl=True,
            dead_letter_queue=sqs.DeadLetterQueue(
                max_receive_count=3,
                queue=self.job_execution_dlq,
            ),
        )

        # DLQ for functions that are invoked asynchronously (Event
        # invocation) so we do not drop work silently on failure.
        self.async_invoke_dlq = sqs.Queue(
            self,
            f"{self.config.stack_name}-AsyncInvokeDLQ",
            queue_name=f"{self.config.stack_name}-async-invoke-dlq",
            retention_period=Duration.days(14),
            encryption=sqs.QueueEncryption.SQS_MANAGED,
            enforce_ssl=True,
        )

        # Create Lambda functions
        self.agent_management_function = job_functions.create_agent_management_function(self)
        self.task_management_function = job_functions.create_task_management_function(self)
        self.task_execution_function = job_functions.create_task_execution_function(self)
        self.scheduler_function = job_functions.create_scheduler_function(self)

        self.conversation_management_function = (
            job_functions.create_conversation_management_function(self)
        )
        self.signal_management_function = signal_chat_functions.create_signal_management_function(
            self
        )
        self.signal_processor_function = signal_chat_functions.create_signal_processor_function(
            self
        )
        # Chat execution must be built before chat management so the latter
        # can reference its ARN for async invocation.
        self.chat_execution_function = signal_chat_functions.create_chat_execution_function(self)
        self.chat_management_function = signal_chat_functions.create_chat_management_function(self)

        # Create API Gateway resources
        self.api_gateway = api.create_api_gateway(self)

        # Create CloudFront distribution with API behavior
        self.distribution = frontend.create_cloudfront_distribution(self)

        # Set ALLOWED_ORIGIN on all Lambda functions now that distribution is created
        allowed_origin = f"https://{self.distribution.distribution_domain_name}"
        for fn in [
            self.agent_management_function,
            self.task_management_function,
            self.task_execution_function,
            self.conversation_management_function,
            self.signal_management_function,
            self.signal_processor_function,
            self.chat_management_function,
            self.chat_execution_function,
        ]:
            fn.add_environment("ALLOWED_ORIGIN", allowed_origin)

        # Add CORS preflight to API Gateway now that CloudFront domain is known
        api.add_cors_preflight(self, allowed_origin)

        # Deploy frontend
        frontend.deploy_frontend(self)

        # Create CloudWatch scheduler
        operations.create_scheduler_rule(self)

        # Create outputs
        operations.configure_helper_logs(self)
        operations.create_operational_alarms(self)
        operations.create_outputs(self)

        # Add cdk-nag suppressions
        operations.add_nag_suppressions(self)
