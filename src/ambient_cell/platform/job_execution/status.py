# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Job status + execution-log persistence helpers."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

from aws_lambda_powertools import Logger
from aws_lambda_powertools.metrics import Metrics, MetricUnit
from boto3.dynamodb.conditions import Attr
from botocore.exceptions import ClientError

from ambient_cell.platform.job_execution.clients import task_table

logger = Logger(service="job-execution", level="INFO", child=True)
metrics = Metrics(namespace="AmbientAgents", service="job-execution")


def update_task_status(job_id: str, status: str, error_message: Optional[str] = None) -> None:
    """Set job status (and optionally an error message) atomically."""
    try:
        update_expression = "SET #status = :status, updatedAt = :updatedAt"
        values: Dict[str, Any] = {
            ":status": status,
            ":updatedAt": datetime.utcnow().isoformat(),
        }
        if error_message:
            update_expression += ", errorMessage = :errorMessage"
            values[":errorMessage"] = error_message
        task_table.update_item(
            Key={"jobId": job_id},
            UpdateExpression=update_expression,
            ExpressionAttributeNames={"#status": "status"},
            ExpressionAttributeValues=values,
        )
    except Exception as exc:  # pylint: disable=broad-except
        logger.error(
            "Job status update failed",
            extra={"error_type": type(exc).__name__},
        )
        raise


def claim_handover(
    job_id: str, user_id: str, revision: str, admission_id: str
) -> Optional[Dict[str, Any]]:
    """Consume the exact interrupted revision before admitting a clarification."""
    now = datetime.utcnow().isoformat()
    try:
        result = task_table.update_item(
            Key={"jobId": job_id},
            UpdateExpression=(
                "SET #status = :busy, requiresAction = :cleared, updatedAt = :now, "
                "handoverDelivery = :receipt REMOVE clarificationSurface"
            ),
            ConditionExpression=(
                Attr("userId").eq(user_id)
                & Attr("status").eq("interrupted")
                & Attr("requiresAction").eq(True)
                & Attr("updatedAt").eq(revision)
            ),
            ExpressionAttributeNames={"#status": "status"},
            ExpressionAttributeValues={
                ":busy": "busy",
                ":cleared": False,
                ":now": now,
                ":receipt": {
                    "revision": revision,
                    "admissionId": admission_id,
                    "phase": "claimed",
                    "recordedAt": now,
                },
            },
            ReturnValues="ALL_OLD",
        )
    except task_table.meta.client.exceptions.ConditionalCheckFailedException:
        return None
    return result["Attributes"]


def fail_handover_before_send(job_id: str, user_id: str, admission_id: str, message: str) -> None:
    """Expose recovery guidance while retaining the receipt as pre-send evidence."""
    task_table.update_item(
        Key={"jobId": job_id},
        UpdateExpression="SET #status = :error, errorMessage = :message, updatedAt = :now",
        ConditionExpression=(
            Attr("userId").eq(user_id)
            & Attr("status").eq("busy")
            & Attr("handoverDelivery.admissionId").eq(admission_id)
            & Attr("handoverDelivery.phase").eq("claimed")
        ),
        ExpressionAttributeNames={"#status": "status"},
        ExpressionAttributeValues={
            ":error": "error",
            ":message": message,
            ":now": datetime.utcnow().isoformat(),
        },
    )


def record_handover_delivery(
    job_id: str, user_id: str, admission_id: str, *, message_id: Optional[str] = None
) -> None:
    """Advance only this admission's receipt without changing worker-owned state."""
    phase = "acknowledged" if message_id else "sending"
    previous = "sending" if message_id else "claimed"
    update = "SET handoverDelivery.#phase = :phase, handoverDelivery.recordedAt = :now"
    values = {
        ":phase": phase,
        ":now": datetime.utcnow().isoformat(),
    }
    if message_id:
        update += ", handoverDelivery.messageId = :messageId"
        values[":messageId"] = message_id
    task_table.update_item(
        Key={"jobId": job_id},
        UpdateExpression=update,
        ConditionExpression=(
            Attr("userId").eq(user_id)
            & Attr("handoverDelivery.admissionId").eq(admission_id)
            & Attr("handoverDelivery.phase").eq(previous)
        ),
        ExpressionAttributeNames={"#phase": "phase"},
        ExpressionAttributeValues=values,
    )


def observe_handover_delivery(job_id: str, admission_id: str, message_id: str) -> None:
    """Retain the first observed message for the current admission."""
    try:
        task_table.update_item(
            Key={"jobId": job_id},
            UpdateExpression=(
                "SET handoverDelivery.observedMessageId = :messageId, "
                "handoverDelivery.observedAt = :now"
            ),
            ConditionExpression=(
                Attr("handoverDelivery.admissionId").eq(admission_id)
                & Attr("handoverDelivery.phase").is_in(["sending", "acknowledged"])
                & Attr("handoverDelivery.observedMessageId").not_exists()
            ),
            ExpressionAttributeValues={
                ":messageId": message_id,
                ":now": datetime.utcnow().isoformat(),
            },
        )
    except task_table.meta.client.exceptions.ConditionalCheckFailedException:
        return


def append_execution_log(job_id: str, level: str, message: str) -> None:
    """Bound preview entries to1024 UTF-8 bytes and100 entries per job.

    A count-condition conflict emits a capacity metric/warning. Other validation
    or storage failures propagate; logs cannot grow the item without limit.
    """
    safe_message = message.encode("utf-8")[:1024].decode("utf-8", errors="ignore")
    entry = {
        "level": level,
        "message": safe_message,
        "timestamp": datetime.utcnow().isoformat(),
    }
    try:
        task_table.update_item(
            Key={"jobId": job_id},
            UpdateExpression=(
                "SET executionLogs = list_append(if_not_exists(executionLogs, :empty), :entry)"
            ),
            ConditionExpression="attribute_not_exists(executionLogs) OR size(executionLogs) < :max_logs",
            ExpressionAttributeValues={":empty": [], ":entry": [entry], ":max_logs": 100},
        )
    except ClientError as exc:
        if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
            logger.warning(
                "Execution log capacity reached; consult CloudWatch",
                extra={"jobId": job_id},
            )
            metrics.add_metric(
                name="ExecutionLogTruncated",
                unit=MetricUnit.Count,
                value=1,
            )
        else:
            logger.error(
                "Execution log storage failed",
                extra={"error_type": type(exc).__name__},
            )
            raise


def bind_handover_execution(job_id: str, admission_id: str, message_id: str) -> bool:
    """Bind the current admission to one physical message, including redelivery."""
    binding = Attr("handoverDelivery.executionMessageId")
    try:
        task_table.update_item(
            Key={"jobId": job_id},
            UpdateExpression="SET handoverDelivery.executionMessageId = :message",
            ConditionExpression=(
                Attr("handoverDelivery.admissionId").eq(admission_id)
                & Attr("handoverDelivery.phase").is_in(["sending", "acknowledged"])
                & (binding.not_exists() | binding.eq(message_id))
            ),
            ExpressionAttributeValues={":message": message_id},
        )
    except task_table.meta.client.exceptions.ConditionalCheckFailedException:
        return False
    return True


def claim_execution(
    job: Dict[str, Any], message_id: str, *, admission_id: Optional[str] = None
) -> bool:
    """Compare-and-set ownership; a stale reader cannot displace a newer turn."""
    previous = job.get("executionOwner")
    values = {":owner": message_id, ":busy": "busy", ":now": datetime.utcnow().isoformat()}
    condition = "attribute_not_exists(executionOwner)"
    if admission_id is not None:
        owner = Attr("executionOwner")
        owner_matches = owner.not_exists() if previous is None else owner.eq(previous)
        condition = (
            owner_matches
            & Attr("handoverDelivery.admissionId").eq(admission_id)
            & Attr("handoverDelivery.executionMessageId").eq(message_id)
            & Attr("status").eq("busy")
            & Attr("updatedAt").eq(job["updatedAt"])
        )
    elif previous is not None:
        condition = "executionOwner = :previous"
        values[":previous"] = previous
    try:
        task_table.update_item(
            Key={"jobId": job["jobId"]},
            UpdateExpression="SET executionOwner = :owner, #status = :busy, updatedAt = :now",
            ConditionExpression=condition,
            ExpressionAttributeNames={"#status": "status"},
            ExpressionAttributeValues=values,
        )
        return True
    except ClientError as exc:
        if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return False
        raise


def publish_execution(
    job_id: str,
    message_id: str,
    status: str,
    text: str,
    *,
    admission_id: Optional[str] = None,
    clarification_surface: Optional[str] = None,
) -> bool:
    """Atomically publish a complete result only for the current execution."""
    values = {
        ":owner": message_id,
        ":status": status,
        ":action": status == "interrupted",
        ":text": text,
        ":now": datetime.utcnow().isoformat(),
    }
    expression = "SET #status = :status, requiresAction = :action, updatedAt = :now"
    if status == "error":
        expression += ", errorMessage = :text REMOVE finalResult"
    elif status == "completed":
        expression += ", finalResult = :text REMOVE errorMessage"
    else:
        values.pop(":text")
        expression += " REMOVE finalResult, errorMessage"
    if status == "interrupted" and clarification_surface is not None:
        expression = expression.replace(" REMOVE", ", clarificationSurface = :surface REMOVE")
        values[":surface"] = clarification_surface
    else:
        expression += ", clarificationSurface"
    condition = "executionOwner = :owner"
    if admission_id is not None:
        values.pop(":owner")
        condition = (
            Attr("executionOwner").eq(message_id)
            & Attr("handoverDelivery.admissionId").eq(admission_id)
            & Attr("handoverDelivery.executionMessageId").eq(message_id)
        )
    try:
        task_table.update_item(
            Key={"jobId": job_id},
            UpdateExpression=expression,
            ConditionExpression=condition,
            ExpressionAttributeNames={"#status": "status"},
            ExpressionAttributeValues=values,
        )
        return True
    except ClientError as exc:
        if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return False
        raise
