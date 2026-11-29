"""Offline materialization of work for one approved plan intent."""

import json
from datetime import UTC, datetime
from hashlib import sha256

from boto3.dynamodb.types import TypeSerializer


def materialize_plan_work(
    client, *, plan_table: str, work_table: str, intent: dict[str, str], artifact: bytes
) -> dict[str, str] | None:
    """Verify exact artifact bytes and create one pending work record with its receipt."""
    plan_id = intent["planId"]
    revision = intent["revision"]
    digest = intent["digest"]
    if not isinstance(artifact, bytes) or not artifact or sha256(artifact).hexdigest() != digest:
        raise ValueError("Plan artifact does not match the approved digest")
    identity = {"planId": plan_id, "revision": revision, "digest": digest}
    work_id = sha256(json.dumps([plan_id, revision, digest]).encode()).hexdigest()
    receipt = {
        **identity,
        "workId": work_id,
        "intentRecordedAt": intent["recordedAt"],
        "recordedAt": datetime.now(UTC).isoformat(),
    }
    serializer = TypeSerializer()

    def encode(values):
        return {key: serializer.serialize(value) for key, value in values.items()}

    try:
        client.transact_write_items(
            TransactItems=[
                {
                    "Update": {
                        "TableName": plan_table,
                        "Key": encode({"planId": plan_id}),
                        "UpdateExpression": "SET dispatchReceipt = :receipt",
                        "ConditionExpression": (
                            "#revision = :revision AND #digest = :digest "
                            "AND dispatchIntent = :intent AND decisionReceipt.#decision = :approved "
                            "AND decisionReceipt.planId = :plan "
                            "AND decisionReceipt.#revision = :revision "
                            "AND decisionReceipt.#digest = :digest "
                            "AND decisionReceipt.recordedAt = :intentTime "
                            "AND attribute_not_exists(dispatchReceipt)"
                        ),
                        "ExpressionAttributeNames": {
                            "#revision": "revision",
                            "#digest": "digest",
                            "#decision": "decision",
                        },
                        "ExpressionAttributeValues": encode(
                            {
                                ":plan": plan_id,
                                ":revision": revision,
                                ":digest": digest,
                                ":intent": intent,
                                ":intentTime": intent["recordedAt"],
                                ":approved": "approve",
                                ":receipt": receipt,
                            }
                        ),
                    }
                },
                {
                    "Put": {
                        "TableName": work_table,
                        "Item": encode({**receipt, "state": "pending"}),
                        "ConditionExpression": "attribute_not_exists(workId)",
                    }
                },
            ]
        )
    except client.exceptions.TransactionCanceledException as exc:
        reasons = {reason.get("Code") for reason in exc.response.get("CancellationReasons", [])}
        if "ConditionalCheckFailed" in reasons and reasons <= {"None", "ConditionalCheckFailed"}:
            return None
        raise
    return receipt
