# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Signal CRUD, ownership, and validation using injected storage and notifications."""

import json
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, Optional

from aws_lambda_powertools import Logger
from botocore.exceptions import ClientError

from ambient_cell.platform.authz import is_owner

logger = Logger(service="signal-management", level="INFO")


def decimal_default(obj):
    """JSON serializer for objects not serializable by default json code"""
    if isinstance(obj, Decimal):
        return int(obj) if obj % 1 == 0 else float(obj)
    raise TypeError


class SignalService:
    def __init__(
        self, dynamodb, signals_table, agent_registry_table, allowed_signal_bucket, notifications
    ):
        self.dynamodb = dynamodb
        self.signals_table = signals_table
        self.agent_registry_table = agent_registry_table
        self.allowed_signal_bucket = allowed_signal_bucket
        self.notifications = notifications

    def _validate_signal_bucket(self, configuration: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Reject any configured bucketName that isn't the platform's own bucket.
        Returns an error response dict if the configured bucket is not
        allowed, or None if the configuration is acceptable (including the
        case where no bucketName is set - other signal types don't need one).
        """
        bucket_name = configuration.get("bucketName")
        if not bucket_name:
            return None
        if not self.allowed_signal_bucket:
            logger.error("ALLOWED_SIGNAL_BUCKET is not configured")
            return {
                "statusCode": 500,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({"error": "Signal bucket is not configured"}),
            }
        if bucket_name.strip() != self.allowed_signal_bucket:
            return {
                "statusCode": 400,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps(
                    {
                        "error": (
                            "bucketName must be the platform-managed signal "
                            f"uploads bucket: {self.allowed_signal_bucket}"
                        )
                    }
                ),
            }
        return None

    def get_user_id_from_event(self, event: Dict[str, Any]) -> str:
        """Extract user ID from the event context.
        Raises instead of returning a shared "unknown" sentinel on failure.
        The old fallback failed open: every caller whose identity couldn't
        be extracted collapsed onto the same fake userId, which meant they
        all passed each other's ownership checks (including for
        autoExecute signals). Every other handler in this platform
        (job_management, chat_management, conversation_management) fails
        closed on missing identity; this matches that behavior.
        """
        claims = event.get("requestContext", {}).get("authorizer", {}).get("claims", {})
        user_id = claims.get("sub") or claims.get("cognito:username")
        if not user_id:
            raise PermissionError("Unable to determine user identity from request")
        return user_id

    def _verify_agent(self, agent_id, user_id):
        agent_table = self.dynamodb.Table(self.agent_registry_table)
        try:
            agent_response = agent_table.get_item(Key={"agentId": agent_id})
            if "Item" not in agent_response:
                return {
                    "statusCode": 404,
                    "headers": {"Content-Type": "application/json"},
                    "body": json.dumps({"error": "Agent not found"}),
                }
            if not is_owner(agent_response["Item"], user_id):
                return {
                    "statusCode": 403,
                    "headers": {"Content-Type": "application/json"},
                    "body": json.dumps({"error": "Access denied to agent"}),
                }
        except ClientError as e:
            logger.exception("Agent verification failed", extra={"error": str(e)})
            return {
                "statusCode": 500,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({"error": "Failed to verify agent"}),
            }
        return None

    def create_signal(self, event: Dict[str, Any]) -> Dict[str, Any]:
        """Create a new ambient signal"""
        try:
            body = json.loads(event.get("body", "{}"))
            user_id = self.get_user_id_from_event(event)
            required_fields = ["signalName", "signalType", "agentId"]
            for field in required_fields:
                if not body.get(field):
                    return {
                        "statusCode": 400,
                        "headers": {"Content-Type": "application/json"},
                        "body": json.dumps({"error": f"Missing required field: {field}"}),
                    }
            agent_error = self._verify_agent(body["agentId"], user_id)
            if agent_error:
                return agent_error
            signal_id = str(uuid.uuid4())
            now = datetime.now(timezone.utc).isoformat()
            configuration = body.get("configuration", {}) or {}
            self._normalize_configuration(configuration)
            bucket_error = self._validate_signal_bucket(configuration)
            if bucket_error:
                return bucket_error
            auto_execute = bool(body.get("autoExecute", False))
            signal_item = {
                "signalId": signal_id,
                "userId": user_id,
                "signalName": body["signalName"],
                "signalType": body["signalType"],
                "agentId": body["agentId"],
                "description": body.get("description", ""),
                "configuration": configuration,
                "enabled": body.get("enabled", True),
                "autoExecute": auto_execute,
                "triggerCount": 0,
                "createdAt": now,
                "updatedAt": now,
            }
            bucket_name = configuration.get("bucketName")
            if bucket_name:
                signal_item["bucketName"] = bucket_name
            signals_table = self.dynamodb.Table(self.signals_table)
            signals_table.put_item(Item=signal_item)
            if signal_item["enabled"] and signal_item["signalType"] == "s3_file_upload":
                self.notifications.create_s3_trigger(signal_item)
            logger.info(
                "Signal created successfully",
                extra={
                    "signal_id": signal_id,
                    "user_id": user_id,
                    "signal_name": body["signalName"],
                },
            )
            return {
                "statusCode": 201,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps(signal_item),
            }
        except json.JSONDecodeError:
            return {
                "statusCode": 400,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({"error": "Invalid JSON in request body"}),
            }
        except Exception as e:
            logger.exception("Signal creation failed", extra={"error": str(e)})
            return {
                "statusCode": 500,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({"error": "Internal server error"}),
            }

    def list_signals(self, event: Dict[str, Any]) -> Dict[str, Any]:
        """List signals for the authenticated user"""
        try:
            user_id = self.get_user_id_from_event(event)
            query_params = event.get("queryStringParameters") or {}
            page = int(query_params.get("page", 1))
            page_size = min(int(query_params.get("pageSize", 10)), 100)
            status_filter = query_params.get("status")
            signal_type_filter = query_params.get("signalType")
            agent_id_filter = query_params.get("agentId")
            signals_table = self.dynamodb.Table(self.signals_table)
            try:
                response = signals_table.query(
                    IndexName="userId-signalName-index",
                    KeyConditionExpression="userId = :userId",
                    ExpressionAttributeValues={":userId": user_id},
                )
                signals = response.get("Items", [])
            except ClientError as e:
                logger.exception("GSI query failed for signal listing", extra={"error": str(e)})
                signals = []
            if status_filter:
                if status_filter == "active":
                    signals = [s for s in signals if s.get("enabled", False)]
                elif status_filter == "inactive":
                    signals = [s for s in signals if not s.get("enabled", False)]
            if signal_type_filter:
                signals = [s for s in signals if s.get("signalType") == signal_type_filter]
            if agent_id_filter:
                signals = [s for s in signals if s.get("agentId") == agent_id_filter]
            signals.sort(key=lambda x: x.get("createdAt", ""), reverse=True)
            total = len(signals)
            start_idx = (page - 1) * page_size
            end_idx = start_idx + page_size
            paginated_signals = signals[start_idx:end_idx]
            return {
                "statusCode": 200,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps(
                    {
                        "signals": paginated_signals,
                        "total": total,
                        "page": page,
                        "pageSize": page_size,
                    },
                    default=decimal_default,
                ),
            }
        except Exception as e:
            logger.exception("Signal listing failed", extra={"error": str(e)})
            return {
                "statusCode": 500,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({"error": "Internal server error"}),
            }

    def get_signal(self, event: Dict[str, Any]) -> Dict[str, Any]:
        """Get a specific signal by ID"""
        try:
            signal_id = event["pathParameters"]["signalId"]
            user_id = self.get_user_id_from_event(event)
            signals_table = self.dynamodb.Table(self.signals_table)
            response = signals_table.get_item(Key={"signalId": signal_id})
            if "Item" not in response:
                return {
                    "statusCode": 404,
                    "headers": {"Content-Type": "application/json"},
                    "body": json.dumps({"error": "Signal not found"}),
                }
            signal = response["Item"]
            if signal.get("userId") != user_id:
                return {
                    "statusCode": 403,
                    "headers": {"Content-Type": "application/json"},
                    "body": json.dumps({"error": "Access denied"}),
                }
            return {
                "statusCode": 200,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps(signal, default=decimal_default),
            }
        except Exception as e:
            logger.exception("Signal retrieval failed", extra={"error": str(e)})
            return {
                "statusCode": 500,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({"error": "Internal server error"}),
            }

    def _configuration_update(self, body, update_expression, expression_values):
        if "configuration" in body:
            new_configuration = body["configuration"] or {}
            self._normalize_configuration(new_configuration)
            bucket_error = self._validate_signal_bucket(new_configuration)
            if bucket_error:
                return update_expression, bucket_error
            update_expression += ", configuration = :configuration"
            expression_values[":configuration"] = new_configuration
            new_bucket = new_configuration.get("bucketName")
            if new_bucket:
                update_expression += ", bucketName = :bucketName"
                expression_values[":bucketName"] = new_bucket
            else:
                update_expression += " REMOVE bucketName"
        return update_expression, None

    def _normalize_configuration(self, configuration):
        for key in ("bucketName", "prefix", "suffix"):
            value = configuration.get(key)
            if isinstance(value, str):
                configuration[key] = value.strip()

    def _update_trigger_enabled(self, signal_id, signal, body):
        if body["enabled"] != signal.get("enabled"):
            if body["enabled"]:
                self.notifications.create_s3_trigger({**signal, **body})
            else:
                self.notifications.delete_s3_trigger(
                    signal_id, signal.get("configuration", {}).get("bucketName")
                )

    def update_signal(self, event: Dict[str, Any]) -> Dict[str, Any]:
        """Update an existing signal"""
        try:
            signal_id = event["pathParameters"]["signalId"]
            user_id = self.get_user_id_from_event(event)
            body = json.loads(event.get("body", "{}"))
            signals_table = self.dynamodb.Table(self.signals_table)
            response = signals_table.get_item(Key={"signalId": signal_id})
            if "Item" not in response:
                return {
                    "statusCode": 404,
                    "headers": {"Content-Type": "application/json"},
                    "body": json.dumps({"error": "Signal not found"}),
                }
            signal = response["Item"]
            if signal.get("userId") != user_id:
                return {
                    "statusCode": 403,
                    "headers": {"Content-Type": "application/json"},
                    "body": json.dumps({"error": "Access denied"}),
                }
            update_expression = "SET updatedAt = :updatedAt"
            expression_values = {":updatedAt": datetime.now(timezone.utc).isoformat()}
            if "signalName" in body:
                update_expression += ", signalName = :signalName"
                expression_values[":signalName"] = body["signalName"]
            if "description" in body:
                update_expression += ", description = :description"
                expression_values[":description"] = body["description"]
            update_expression, bucket_error = self._configuration_update(
                body, update_expression, expression_values
            )
            if bucket_error:
                return bucket_error
            if "enabled" in body:
                update_expression += ", enabled = :enabled"
                expression_values[":enabled"] = body["enabled"]
                self._update_trigger_enabled(signal_id, signal, body)
            if "autoExecute" in body:
                update_expression += ", autoExecute = :autoExecute"
                expression_values[":autoExecute"] = bool(body["autoExecute"])
            response = signals_table.update_item(
                Key={"signalId": signal_id},
                UpdateExpression=update_expression,
                ExpressionAttributeValues=expression_values,
                ReturnValues="ALL_NEW",
            )
            updated_signal = response["Attributes"]
            logger.info(
                "Signal updated successfully",
                extra={"signal_id": signal_id, "user_id": user_id},
            )
            return {
                "statusCode": 200,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps(updated_signal, default=decimal_default),
            }
        except json.JSONDecodeError:
            return {
                "statusCode": 400,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({"error": "Invalid JSON in request body"}),
            }
        except Exception as e:
            logger.exception("Signal update failed", extra={"error": str(e)})
            return {
                "statusCode": 500,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({"error": "Internal server error"}),
            }

    def delete_signal(self, event: Dict[str, Any]) -> Dict[str, Any]:
        """Delete a signal"""
        try:
            signal_id = event["pathParameters"]["signalId"]
            user_id = self.get_user_id_from_event(event)
            signals_table = self.dynamodb.Table(self.signals_table)
            response = signals_table.get_item(Key={"signalId": signal_id})
            if "Item" not in response:
                return {
                    "statusCode": 404,
                    "headers": {"Content-Type": "application/json"},
                    "body": json.dumps({"error": "Signal not found"}),
                }
            signal = response["Item"]
            if signal.get("userId") != user_id:
                return {
                    "statusCode": 403,
                    "headers": {"Content-Type": "application/json"},
                    "body": json.dumps({"error": "Access denied"}),
                }
            self.notifications.delete_s3_trigger(
                signal_id, signal.get("configuration", {}).get("bucketName")
            )
            signals_table.delete_item(Key={"signalId": signal_id})
            logger.info(
                "Signal deleted successfully",
                extra={"signal_id": signal_id, "user_id": user_id},
            )
            return {
                "statusCode": 200,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({"message": "Signal deleted successfully"}),
            }
        except Exception as e:
            logger.exception("Signal deletion failed", extra={"error": str(e)})
            return {
                "statusCode": 500,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({"error": "Internal server error"}),
            }
