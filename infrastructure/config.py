# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
import re
from dataclasses import dataclass
from typing import Dict, List, Optional

from .agent_access import validate_agent_access


@dataclass
class MonitoringConfig:
    """Configuration for CloudWatch monitoring and alerting"""

    alert_email: str
    enable_cloudwatch_alerts: bool = True


@dataclass
class CognitoConfig:
    """Configuration for Cognito users"""

    users: List[str]

    def __post_init__(self):
        if not self.users:
            raise ValueError("At least one Cognito user email must be specified")


@dataclass
class AppConfig:
    stack_name: str
    region: Optional[str] = None
    account: Optional[str] = None
    application_permissions_boundary_arn: Optional[str] = None
    disable_agent_execution: bool = False  # Infrastructure-only rehearsal
    enable_agent_features: bool = False  # Explicit operational profile, not rehearsal
    agent_runtime_arn: Optional[str] = None
    agent_caller_role_arns: Optional[Dict[str, str]] = None
    retain_data_on_delete: bool = False
    enable_api_tracing: bool = True
    enable_waf: bool = False
    cloudfront_cache_disable: bool = False  # Disable CloudFront caching when True
    ip_allow_list: Optional[List[str]] = None
    environment_variables: Optional[Dict[str, str]] = None
    monitoring: Optional[MonitoringConfig] = None
    cognito: Optional[CognitoConfig] = None
    # AWS regions the job-execution/chat-execution Lambda roles are allowed
    # to call bedrock-agentcore:InvokeAgentRuntime in, in addition to this
    # stack's own deploy region (always included). Supports registering an
    # AgentCore runtime in a different region than the backend stack
    # without granting a blanket region wildcard. Defaults to just the
    # stack's own region if not set in config.yml.
    allowed_agent_regions: Optional[List[str]] = None

    def __post_init__(self):
        self._validate_controls()
        if self.environment_variables is None:
            self.environment_variables = {}
        if not self.stack_name:
            raise ValueError("stack_name must be specified in config.yml")

        # Require monitoring config to be explicitly provided
        if self.monitoring is None:
            raise ValueError("monitoring configuration must be specified in config.yml")

        # Require cognito config to be explicitly provided
        if self.cognito is None:
            raise ValueError("cognito configuration must be specified in config.yml")

        if self.allowed_agent_regions is None:
            self.allowed_agent_regions = []

    def _validate_controls(self):
        for name in (
            "disable_agent_execution",
            "enable_agent_features",
            "retain_data_on_delete",
            "enable_api_tracing",
            "enable_waf",
            "cloudfront_cache_disable",
        ):
            if not isinstance(getattr(self, name), bool):
                raise ValueError(f"{name} must be a boolean")
        boundary = self.application_permissions_boundary_arn
        if boundary is not None and (
            not isinstance(boundary, str)
            or not re.fullmatch(
                rf"arn:aws:iam::{self.account}:policy/[A-Za-z0-9_+=,.@/-]+", boundary
            )
        ):
            raise ValueError("Application boundary must be an exact policy ARN in this account")
        if self.disable_agent_execution and not boundary:
            raise ValueError("Infrastructure-only rehearsal requires an application boundary")

        if self.enable_agent_features:
            if (
                self.disable_agent_execution
                or self.region != "us-east-1"
                or self.stack_name != "amb-sandbox"
            ):
                raise ValueError(
                    "Operational agent features require the non-rehearsal sandbox profile"
                )
            if self.agent_runtime_arn is None or self.agent_caller_role_arns is None:
                raise ValueError("Operational agent features require exact runtime and caller ARNs")
            validate_agent_access(
                self.account, boundary, self.agent_runtime_arn, self.agent_caller_role_arns
            )
        elif self.agent_runtime_arn is not None or self.agent_caller_role_arns is not None:
            raise ValueError("Agent runtime and caller ARNs require enable_agent_features")
