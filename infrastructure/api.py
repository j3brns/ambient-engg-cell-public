# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Authenticated REST resources and browser CORS integration.

Builder functions receive the owning stack as their construct scope. This keeps
logical IDs stable while the orchestrator controls dependency ordering.
"""

from aws_cdk import Duration, RemovalPolicy
from aws_cdk import aws_apigateway as apigateway
from aws_cdk import aws_logs as logs
from aws_cdk import aws_wafv2 as wafv2


def create_api_gateway(stack) -> apigateway.RestApi:
    """Create API Gateway for multi-agent platform"""

    # Create access log group
    access_log_group = logs.LogGroup(
        stack,
        f"{stack.config.stack_name}-MultiAgentApiAccessLogs",
        log_group_name=f"{stack.config.stack_name}-multi-agent-api-access-logs",
        retention=logs.RetentionDays.ONE_WEEK,
        removal_policy=RemovalPolicy.RETAIN
        if stack.config.retain_data_on_delete
        else RemovalPolicy.DESTROY,
    )

    api = apigateway.RestApi(
        stack,
        f"{stack.config.stack_name}-MultiAgentAPI",
        rest_api_name=f"{stack.config.stack_name}-multi-agent-api",
        description="Multi-Agent Platform API",
        endpoint_types=[apigateway.EndpointType.REGIONAL],
        deploy_options=apigateway.StageOptions(
            stage_name="prod",
            # Stage-level throttling applies to EVERY request hitting
            # the stage. The usage plan below carries the same
            # rate/burst numbers, but usage-plan throttles only bind
            # to requests presenting an API key - and this API uses
            # Cognito authorizers, not API keys - so without these
            # stage settings the platform would fall back to the
            # account-level default limits only.
            throttling_rate_limit=50,
            throttling_burst_limit=100,
            logging_level=apigateway.MethodLoggingLevel.INFO,
            access_log_destination=apigateway.LogGroupLogDestination(access_log_group),
            access_log_format=apigateway.AccessLogFormat.json_with_standard_fields(
                caller=True,
                http_method=True,
                ip=True,
                protocol=True,
                request_time=True,
                resource_path=True,
                response_length=True,
                status=True,
                user=True,
            ),
            metrics_enabled=True,
            tracing_enabled=stack.config.enable_api_tracing,
        ),
        cloud_watch_role=True,
    )

    # Bound execution logs as well as access logs before enabling stage logging.
    execution_logs = logs.LogGroup(
        stack,
        f"{stack.config.stack_name}-MultiAgentExecutionLogs",
        log_group_name=f"API-Gateway-Execution-Logs_{api.rest_api_id}/prod",
        retention=logs.RetentionDays.ONE_WEEK,
        removal_policy=RemovalPolicy.RETAIN
        if stack.config.retain_data_on_delete
        else RemovalPolicy.DESTROY,
    )
    api.deployment_stage.node.add_dependency(execution_logs)

    # Add request validator
    _request_validator = api.add_request_validator(
        "RequestValidator",
        validate_request_body=True,
        validate_request_parameters=True,
    )

    # Usage plan with a daily quota, layered on top of the
    # stage-level throttling set in `deploy_options` above. The
    # stage throttle is what actually limits anonymous/Cognito
    # traffic (usage-plan throttles only bind to API-key requests,
    # and this API issues no API keys); the plan is kept for its
    # daily quota ceiling and as a place to attach keys if any are
    # added later.
    usage_plan = api.add_usage_plan(
        f"{stack.config.stack_name}-MultiAgentUsagePlan",
        name=f"{stack.config.stack_name}-multi-agent-usage-plan",
        throttle=apigateway.ThrottleSettings(rate_limit=50, burst_limit=100),
        quota=apigateway.QuotaSettings(limit=100000, period=apigateway.Period.DAY),
    )
    usage_plan.add_api_stage(stage=api.deployment_stage)

    # Optional AWS WAFv2 web ACL, gated behind `enable_waf` in
    # config.yml since it adds ongoing cost that isn't needed for a
    # default sample deployment. When enabled, apply AWS-managed
    # rule groups covering common exploits and known bad IPs, plus
    # rate limiting per source IP as defense-in-depth alongside the
    # usage plan above (which limits per-API-key, not per-IP).
    if stack.config.enable_waf:
        web_acl = wafv2.CfnWebACL(
            stack,
            f"{stack.config.stack_name}-MultiAgentWebAcl",
            default_action=wafv2.CfnWebACL.DefaultActionProperty(allow={}),
            scope="REGIONAL",
            visibility_config=wafv2.CfnWebACL.VisibilityConfigProperty(
                cloud_watch_metrics_enabled=True,
                metric_name=f"{stack.config.stack_name}-multi-agent-waf",
                sampled_requests_enabled=True,
            ),
            rules=[
                wafv2.CfnWebACL.RuleProperty(
                    name="AWSManagedRulesCommonRuleSet",
                    priority=0,
                    override_action=wafv2.CfnWebACL.OverrideActionProperty(none={}),
                    statement=wafv2.CfnWebACL.StatementProperty(
                        managed_rule_group_statement=wafv2.CfnWebACL.ManagedRuleGroupStatementProperty(
                            vendor_name="AWS",
                            name="AWSManagedRulesCommonRuleSet",
                        )
                    ),
                    visibility_config=wafv2.CfnWebACL.VisibilityConfigProperty(
                        cloud_watch_metrics_enabled=True,
                        metric_name=f"{stack.config.stack_name}-common-rule-set",
                        sampled_requests_enabled=True,
                    ),
                ),
                wafv2.CfnWebACL.RuleProperty(
                    name="AWSManagedRulesKnownBadInputsRuleSet",
                    priority=1,
                    override_action=wafv2.CfnWebACL.OverrideActionProperty(none={}),
                    statement=wafv2.CfnWebACL.StatementProperty(
                        managed_rule_group_statement=wafv2.CfnWebACL.ManagedRuleGroupStatementProperty(
                            vendor_name="AWS",
                            name="AWSManagedRulesKnownBadInputsRuleSet",
                        )
                    ),
                    visibility_config=wafv2.CfnWebACL.VisibilityConfigProperty(
                        cloud_watch_metrics_enabled=True,
                        metric_name=f"{stack.config.stack_name}-known-bad-inputs",
                        sampled_requests_enabled=True,
                    ),
                ),
                wafv2.CfnWebACL.RuleProperty(
                    name="RateLimitPerIp",
                    priority=2,
                    action=wafv2.CfnWebACL.RuleActionProperty(block={}),
                    statement=wafv2.CfnWebACL.StatementProperty(
                        rate_based_statement=wafv2.CfnWebACL.RateBasedStatementProperty(
                            limit=2000,
                            aggregate_key_type="IP",
                        )
                    ),
                    visibility_config=wafv2.CfnWebACL.VisibilityConfigProperty(
                        cloud_watch_metrics_enabled=True,
                        metric_name=f"{stack.config.stack_name}-rate-limit-per-ip",
                        sampled_requests_enabled=True,
                    ),
                ),
            ]
            + (
                [
                    wafv2.CfnWebACL.RuleProperty(
                        name="IpAllowList",
                        priority=3,
                        action=wafv2.CfnWebACL.RuleActionProperty(block={}),
                        statement=wafv2.CfnWebACL.StatementProperty(
                            not_statement=wafv2.CfnWebACL.NotStatementProperty(
                                statement=wafv2.CfnWebACL.StatementProperty(
                                    ip_set_reference_statement=wafv2.CfnWebACL.IPSetReferenceStatementProperty(
                                        arn=wafv2.CfnIPSet(
                                            stack,
                                            f"{stack.config.stack_name}-MultiAgentIpAllowSet",
                                            addresses=stack.config.ip_allow_list,
                                            ip_address_version="IPV4",
                                            scope="REGIONAL",
                                        ).attr_arn
                                    )
                                )
                            )
                        ),
                        visibility_config=wafv2.CfnWebACL.VisibilityConfigProperty(
                            cloud_watch_metrics_enabled=True,
                            metric_name=f"{stack.config.stack_name}-ip-allow-list",
                            sampled_requests_enabled=True,
                        ),
                    )
                ]
                if stack.config.ip_allow_list
                else []
            ),
        )

        wafv2.CfnWebACLAssociation(
            stack,
            f"{stack.config.stack_name}-MultiAgentWebAclAssociation",
            resource_arn=(
                f"arn:aws:apigateway:{stack.region}::/restapis/"
                f"{api.rest_api_id}/stages/{api.deployment_stage.stage_name}"
            ),
            web_acl_arn=web_acl.attr_arn,
        )

    # Create Cognito authorizer using the passed user pool
    authorizer = None
    if stack.user_pool:
        authorizer = apigateway.CognitoUserPoolsAuthorizer(
            stack,
            f"{stack.config.stack_name}-MultiAgentAuthorizer",
            cognito_user_pools=[stack.user_pool],
        )

    _add_agent_management_routes(stack, api, authorizer)

    # Job management routes
    tasks_resource = api.root.add_resource("jobs")
    tasks_resource.add_method(
        "GET",
        apigateway.LambdaIntegration(stack.task_management_function),
        authorization_type=apigateway.AuthorizationType.COGNITO,
        authorizer=authorizer,
    )
    tasks_resource.add_method(
        "POST",
        apigateway.LambdaIntegration(stack.task_management_function),
        authorization_type=apigateway.AuthorizationType.COGNITO,
        authorizer=authorizer,
    )

    task_resource = tasks_resource.add_resource("{jobId}")
    task_resource.add_method(
        "GET",
        apigateway.LambdaIntegration(stack.task_management_function),
        authorization_type=apigateway.AuthorizationType.COGNITO,
        authorizer=authorizer,
    )
    task_resource.add_method(
        "PUT",
        apigateway.LambdaIntegration(stack.task_management_function),
        authorization_type=apigateway.AuthorizationType.COGNITO,
        authorizer=authorizer,
    )
    task_resource.add_method(
        "DELETE",
        apigateway.LambdaIntegration(stack.task_management_function),
        authorization_type=apigateway.AuthorizationType.COGNITO,
        authorizer=authorizer,
    )

    # Job execution route
    execute_resource = task_resource.add_resource("execute")
    execute_resource.add_method(
        "POST",
        apigateway.LambdaIntegration(stack.task_execution_function),
        authorization_type=apigateway.AuthorizationType.COGNITO,
        authorizer=authorizer,
    )

    # Conversation management routes
    conversations_resource = api.root.add_resource("conversations")
    conversation_resource = conversations_resource.add_resource("{sessionId}")

    # Get conversation history
    conversation_resource.add_method(
        "GET",
        apigateway.LambdaIntegration(stack.conversation_management_function),
        authorization_type=apigateway.AuthorizationType.COGNITO,
        authorizer=authorizer,
    )

    # Add message to conversation
    conversation_resource.add_method(
        "POST",
        apigateway.LambdaIntegration(stack.conversation_management_function),
        authorization_type=apigateway.AuthorizationType.COGNITO,
        authorizer=authorizer,
    )

    # Get formatted conversation context
    context_resource = conversation_resource.add_resource("context")
    context_resource.add_method(
        "GET",
        apigateway.LambdaIntegration(stack.conversation_management_function),
        authorization_type=apigateway.AuthorizationType.COGNITO,
        authorizer=authorizer,
    )

    # Signal management routes
    signals_resource = api.root.add_resource("signals")
    signals_resource.add_method(
        "GET",
        apigateway.LambdaIntegration(stack.signal_management_function),
        authorization_type=apigateway.AuthorizationType.COGNITO,
        authorizer=authorizer,
    )
    signals_resource.add_method(
        "POST",
        apigateway.LambdaIntegration(stack.signal_management_function),
        authorization_type=apigateway.AuthorizationType.COGNITO,
        authorizer=authorizer,
    )

    signal_resource = signals_resource.add_resource("{signalId}")
    signal_resource.add_method(
        "GET",
        apigateway.LambdaIntegration(stack.signal_management_function),
        authorization_type=apigateway.AuthorizationType.COGNITO,
        authorizer=authorizer,
    )
    signal_resource.add_method(
        "PUT",
        apigateway.LambdaIntegration(stack.signal_management_function),
        authorization_type=apigateway.AuthorizationType.COGNITO,
        authorizer=authorizer,
    )
    signal_resource.add_method(
        "DELETE",
        apigateway.LambdaIntegration(stack.signal_management_function),
        authorization_type=apigateway.AuthorizationType.COGNITO,
        authorizer=authorizer,
    )

    # Chat routes - standalone agent chat decoupled from jobs.
    chats_resource = api.root.add_resource("chats")
    chats_resource.add_method(
        "GET",
        apigateway.LambdaIntegration(stack.chat_management_function),
        authorization_type=apigateway.AuthorizationType.COGNITO,
        authorizer=authorizer,
    )
    chats_resource.add_method(
        "POST",
        apigateway.LambdaIntegration(stack.chat_management_function),
        authorization_type=apigateway.AuthorizationType.COGNITO,
        authorizer=authorizer,
    )

    chat_thread_resource = chats_resource.add_resource("{threadId}")
    chat_thread_resource.add_method(
        "GET",
        apigateway.LambdaIntegration(stack.chat_management_function),
        authorization_type=apigateway.AuthorizationType.COGNITO,
        authorizer=authorizer,
    )
    chat_thread_resource.add_method(
        "DELETE",
        apigateway.LambdaIntegration(stack.chat_management_function),
        authorization_type=apigateway.AuthorizationType.COGNITO,
        authorizer=authorizer,
    )

    chat_messages_resource = chat_thread_resource.add_resource("messages")
    chat_messages_resource.add_method(
        "POST",
        apigateway.LambdaIntegration(stack.chat_management_function),
        authorization_type=apigateway.AuthorizationType.COGNITO,
        authorizer=authorizer,
    )

    return api


def add_cors_preflight(stack, allowed_origin: str):
    """Add CORS preflight OPTIONS responses scoped to the CloudFront domain"""
    cors_kwargs = {
        "allow_origins": [allowed_origin],
        "allow_methods": apigateway.Cors.ALL_METHODS,
        "allow_headers": [
            "Content-Type",
            "Authorization",
            "X-Amz-Date",
            "X-Amz-Security-Token",
        ],
        "max_age": Duration.minutes(10),
    }

    # Add OPTIONS to all API resources
    for child in stack.api_gateway.root.node.find_all():
        if isinstance(child, apigateway.Resource):
            child.add_cors_preflight(**cors_kwargs)


def _add_agent_management_routes(stack, api, authorizer):
    """Compose the agent registry resource family under its existing API scope."""
    # Agent management routes
    agents_resource = api.root.add_resource("agents")
    agents_resource.add_method(
        "GET",
        apigateway.LambdaIntegration(stack.agent_management_function),
        authorization_type=apigateway.AuthorizationType.COGNITO,
        authorizer=authorizer,
    )
    agents_resource.add_method(
        "POST",
        apigateway.LambdaIntegration(stack.agent_management_function),
        authorization_type=apigateway.AuthorizationType.COGNITO,
        authorizer=authorizer,
    )

    agent_resource = agents_resource.add_resource("{agentId}")
    agent_resource.add_method(
        "GET",
        apigateway.LambdaIntegration(stack.agent_management_function),
        authorization_type=apigateway.AuthorizationType.COGNITO,
        authorizer=authorizer,
    )
    agent_resource.add_method(
        "PUT",
        apigateway.LambdaIntegration(stack.agent_management_function),
        authorization_type=apigateway.AuthorizationType.COGNITO,
        authorizer=authorizer,
    )
    agent_resource.add_method(
        "DELETE",
        apigateway.LambdaIntegration(stack.agent_management_function),
        authorization_type=apigateway.AuthorizationType.COGNITO,
        authorizer=authorizer,
    )

    # Agent test route
    test_resource = agent_resource.add_resource("test")
    test_resource.add_method(
        "POST",
        apigateway.LambdaIntegration(stack.agent_management_function),
        authorization_type=apigateway.AuthorizationType.COGNITO,
        authorizer=authorizer,
    )
