"""TTL-scoped queue result recovery; this is not an invocation lease.

A runtime may act before transport or checkpoint persistence fails. Such
uncertain outcomes still require external-effect reconciliation.
"""

from __future__ import annotations

import hashlib
import json
import time
from typing import Any, Dict

from boto3.dynamodb.types import TypeSerializer
from botocore.exceptions import ClientError

from ambient_cell.platform.job_execution.clients import (
    CONVERSATION_STORE_TABLE,
    IDEMPOTENCY_TABLE,
    TASK_REGISTRY_TABLE,
    dynamodb,
    dynamodb_transaction_client,
)

RETENTION_SECONDS = 17 * 24 * 60 * 60
# Leave ample space below DynamoDB's 400 KiB per-item limit for metadata.
MAX_RESULT_BYTES = 300 * 1024


def _table():
    if not IDEMPOTENCY_TABLE:
        raise RuntimeError("Queued execution requires IDEMPOTENCY_TABLE")
    return dynamodb.Table(IDEMPOTENCY_TABLE)


def checkpoint_id(message_id: str) -> str:
    return "job-result#" + hashlib.sha256(message_id.encode()).hexdigest()


def load(message_id: str) -> Dict[str, Any] | None:
    return (
        _table()
        .get_item(
            Key={"id": checkpoint_id(message_id)},
            ConsistentRead=True,
        )
        .get("Item")
    )


def begin(message_id: str, identity: str) -> bool:
    """Durably fence one queue-message invocation before contacting the runtime.

    An existing marker means an uncertain remote outcome, not permission to retry.
    A transport error writing the marker also prevents invocation. An operator must
    reconcile the runtime before deliberately admitting a new attempt.
    """
    try:
        _table().put_item(
            Item={
                "id": "job-invocation#" + hashlib.sha256(message_id.encode()).hexdigest(),
                "identity": identity,
                "state": "invoking",
                "expiration": int(time.time()) + RETENTION_SECONDS,
            },
            ConditionExpression="attribute_not_exists(id)",
        )
        return True
    except ClientError as exc:
        if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return False
        raise


def save(message_id: str, result: Dict[str, Any]) -> None:
    """Persist a bounded result before downstream writes; never overwrite it."""
    if len(json.dumps(result, ensure_ascii=False).encode()) > MAX_RESULT_BYTES:
        raise ValueError("Agent result exceeds checkpoint size limit; reconciliation required")
    _table().put_item(
        Item={
            **result,
            "id": checkpoint_id(message_id),
            "expiration": int(time.time()) + RETENTION_SECONDS,
            "conversationSaved": False,
        },
        ConditionExpression="attribute_not_exists(id)",
    )


def commit_conversation(
    message_id: str, request: Dict[str, Any], job_id: str, *, admission_id: str | None = None
) -> None:
    """Append messages and mark recovery progress in one DynamoDB transaction.

    Conditional conflicts and ambiguous transaction failures propagate. A retry
    reads the checkpoint and skips an append already committed by this operation.
    """
    if not job_id:
        raise ValueError("Conversation checkpoint transaction requires job ownership")
    _table()  # Fail explicitly before obtaining a client if not configured.
    serializer = TypeSerializer()

    def encode(values):
        return {key: serializer.serialize(value) for key, value in values.items()}

    update = dict(request)
    update["TableName"] = CONVERSATION_STORE_TABLE
    update["Key"] = encode(update["Key"])
    update["ExpressionAttributeValues"] = encode(update["ExpressionAttributeValues"])
    writes = [
        {"Update": update},
        {
            "Update": {
                "TableName": IDEMPOTENCY_TABLE,
                "Key": encode({"id": checkpoint_id(message_id)}),
                "UpdateExpression": "SET conversationSaved = :yes",
                "ConditionExpression": "conversationSaved = :no",
                "ExpressionAttributeValues": encode({":yes": True, ":no": False}),
            }
        },
    ]
    condition = "executionOwner = :owner"
    values = {":owner": message_id}
    if admission_id is not None:
        condition += (
            " AND handoverDelivery.admissionId = :admission"
            " AND handoverDelivery.executionMessageId = :owner"
        )
        values[":admission"] = admission_id
    writes.append(
        {
            "ConditionCheck": {
                "TableName": TASK_REGISTRY_TABLE,
                "Key": encode({"jobId": job_id}),
                "ConditionExpression": condition,
                "ExpressionAttributeValues": encode(values),
            }
        }
    )
    dynamodb_transaction_client.transact_write_items(TransactItems=writes)
