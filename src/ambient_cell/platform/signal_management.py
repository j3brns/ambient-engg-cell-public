# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Lambda HTTP routing and lazy composition for ambient signal management."""

import json
import os
from typing import Any, Callable, Dict

import boto3
from aws_lambda_powertools import Logger

from ambient_cell.platform.signal_api_service import SignalService
from ambient_cell.platform.signal_notifications import S3SignalNotifications

logger = Logger(service="signal-management", level="INFO")


def resolve_account_id() -> str:
    """Resolve identity only when an S3 permission operation requires it."""
    return boto3.client("sts").get_caller_identity()["Account"]


def build_signal_service() -> SignalService:
    """Compose AWS collaborators for an actual routed request."""
    dynamodb = boto3.resource("dynamodb")
    notifications = S3SignalNotifications(
        dynamodb=dynamodb,
        s3_client=boto3.client("s3"),
        lambda_client=boto3.client("lambda"),
        signals_table=os.environ.get("AMBIENT_SIGNALS_TABLE"),
        processor_function_name=os.environ.get("SIGNAL_PROCESSOR_FUNCTION_NAME"),
        region=os.environ.get("REGION", "us-east-1"),
        account_id_provider=resolve_account_id,
    )
    return SignalService(
        dynamodb=dynamodb,
        signals_table=os.environ.get("AMBIENT_SIGNALS_TABLE"),
        agent_registry_table=os.environ.get("AGENT_REGISTRY_TABLE"),
        allowed_signal_bucket=os.environ.get("ALLOWED_SIGNAL_BUCKET"),
        notifications=notifications,
    )


class SignalAPI:
    """HTTP adapter with explicit, lazy service composition."""

    def __init__(self, service_factory: Callable[[], SignalService]):
        self.service_factory = service_factory

    @staticmethod
    def _operation(method, path):
        if path == "/signals":
            return {"POST": "create_signal", "GET": "list_signals"}.get(method)
        if "/signals/" in path:
            return {"GET": "get_signal", "PUT": "update_signal", "DELETE": "delete_signal"}.get(
                method
            )
        return None

    def handler(self, event: Dict[str, Any], context: Any) -> Dict[str, Any]:
        logger.append_keys(aws_request_id=getattr(context, "aws_request_id", None))
        cors_headers = {}
        try:
            http_method = event.get("httpMethod", "")
            path = event.get("path", "")
            cors_headers = {
                "Access-Control-Allow-Origin": os.environ["ALLOWED_ORIGIN"],
                "Access-Control-Allow-Headers": "Content-Type,Authorization",
                "Access-Control-Allow-Methods": "GET,POST,PUT,DELETE,OPTIONS",
                "Cache-Control": "no-store",
            }
            if http_method == "OPTIONS":
                return {"statusCode": 200, "headers": cors_headers, "body": ""}
            operation = self._operation(http_method, path)
            if operation is None:
                response = {
                    "statusCode": 404,
                    "headers": {"Content-Type": "application/json"},
                    "body": json.dumps({"error": "Not found"}),
                }
            else:
                response = getattr(self.service_factory(), operation)(event)
            response.setdefault("headers", {}).update(cors_headers)
            return response
        except Exception as exc:
            logger.error(
                "Unhandled error in signal management", extra={"error_type": type(exc).__name__}
            )
            return {
                "statusCode": 500,
                "headers": {"Content-Type": "application/json", **cors_headers},
                "body": json.dumps({"error": "Internal server error"}),
            }


def handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    logger.append_keys(aws_request_id=getattr(context, "aws_request_id", None))
    return SignalAPI(build_signal_service).handler(event, context)
