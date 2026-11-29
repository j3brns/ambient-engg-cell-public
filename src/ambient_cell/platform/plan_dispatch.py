"""Offline materialization of work for one approved plan intent."""

import json
from datetime import UTC, datetime
from hashlib import sha256

from boto3.dynamodb.types import TypeSerializer


def _parse_plan_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Plan artifact contains duplicate fields")
    return fields


def _validate_plan_artifact(artifact: bytes, digest: str) -> None:
    if (
        not isinstance(artifact, bytes)
        or not 0 < len(artifact) <= 12_288
        or sha256(artifact).hexdigest() != digest
    ):
        raise ValueError("Plan artifact does not match the approved digest or size limit")
    try:
        plan = json.loads(artifact.decode("utf-8"), object_pairs_hook=_parse_plan_object)
        steps = plan.get("steps") if isinstance(plan, dict) and plan.keys() == {"steps"} else None
        if (
            isinstance(steps, list)
            and 1 <= len(steps) <= 16
            and all(
                isinstance(step, str) and step.strip() and len(step.encode("utf-8")) <= 512
                for step in steps
            )
        ):
            return
    except (ValueError, RecursionError) as exc:
        raise ValueError("Plan artifact has an invalid schema") from exc
    raise ValueError("Plan artifact has an invalid schema")


def materialize_plan_work(
    client, *, plan_table: str, work_table: str, intent: dict[str, str], artifact: bytes
) -> dict[str, str] | None:
    """Verify exact artifact bytes and create one pending work record with its receipt."""
    plan_id = intent["planId"]
    revision = intent["revision"]
    digest = intent["digest"]
    _validate_plan_artifact(artifact, digest)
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
