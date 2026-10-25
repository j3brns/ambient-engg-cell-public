# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Lambda HTTP routing and composition for ambient signal management."""

import json
import os
from typing import Any, Dict

import boto3
from aws_lambda_powertools import Logger
from signal_api_service import SignalService
from signal_notifications import S3SignalNotifications

logger = Logger(service="signal-management", level="INFO")
dynamodb = boto3.resource("dynamodb")
notifications = S3SignalNotifications(
    dynamodb=dynamodb,
    s3_client=boto3.client("s3"),
    lambda_client=boto3.client("lambda"),
    signals_table=os.environ.get("AMBIENT_SIGNALS_TABLE"),
    processor_function_name=os.environ.get("SIGNAL_PROCESSOR_FUNCTION_NAME"),
    region=os.environ.get("REGION", "us-east-1"),
    account_id=boto3.client("sts").get_caller_identity()["Account"],
)
signals = SignalService(
    dynamodb=dynamodb,
    signals_table=os.environ.get("AMBIENT_SIGNALS_TABLE"),
    agent_registry_table=os.environ.get("AGENT_REGISTRY_TABLE"),
    allowed_signal_bucket=os.environ.get("ALLOWED_SIGNAL_BUCKET"),
    notifications=notifications,
)


def handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """Main Lambda handler for signal management"""
    try:
        http_method = event.get("httpMethod", "")
        path = event.get("path", "")

        # Add CORS headers
        cors_headers = {
            "Access-Control-Allow-Origin": os.environ["ALLOWED_ORIGIN"],
            "Access-Control-Allow-Headers": "Content-Type,Authorization",
            "Access-Control-Allow-Methods": "GET,POST,PUT,DELETE,OPTIONS",
            "Cache-Control": "no-store",
        }

        # Handle preflight requests
        if http_method == "OPTIONS":
            return {"statusCode": 200, "headers": cors_headers, "body": ""}

        # Route requests
        if http_method == "POST" and path == "/signals":
            response = signals.create_signal(event)
        elif http_method == "GET" and path == "/signals":
            response = signals.list_signals(event)
        elif http_method == "GET" and "/signals/" in path:
            response = signals.get_signal(event)
        elif http_method == "PUT" and "/signals/" in path:
            response = signals.update_signal(event)
        elif http_method == "DELETE" and "/signals/" in path:
            response = signals.delete_signal(event)
        else:
            response = {
                "statusCode": 404,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({"error": "Not found"}),
            }

        # Add CORS headers to response
        if "headers" not in response:
            response["headers"] = {}
        response["headers"].update(cors_headers)

        return response

    except Exception as e:
        logger.exception(
            "Unhandled error in signal management",
            extra={"error": str(e)},
        )
        return {
            "statusCode": 500,
            "headers": {"Content-Type": "application/json", **cors_headers},
            "body": json.dumps({"error": "Internal server error"}),
        }
