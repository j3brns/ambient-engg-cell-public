"""Offline spike for persisting decisions on application-owned plan revisions."""

import re
from datetime import UTC, datetime

from boto3.dynamodb.conditions import Attr


def record_plan_decision(
    table,
    *,
    plan_id: str,
    revision: str,
    digest: str,
    reviewer_id: str,
    decision: str,
) -> bool:
    """Write one decision. The caller must supply the authenticated reviewer identity."""
    identities = (plan_id, revision, reviewer_id)
    if any(
        not isinstance(value, str) or not value.strip() or len(value) > 128 for value in identities
    ):
        raise ValueError("Plan, revision and reviewer identifiers are required")
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("Plan digest must be a lowercase SHA-256 digest")
    if decision not in ("approve", "request_changes"):
        raise ValueError("Unsupported plan decision")

    try:
        table.update_item(
            Key={"planId": plan_id},
            ConditionExpression=(
                Attr("revision").eq(revision)
                & Attr("digest").eq(digest)
                & Attr("reviewerId").eq(reviewer_id)
                & Attr("decisionReceipt").not_exists()
            ),
            UpdateExpression="SET decisionReceipt = :receipt",
            ExpressionAttributeValues={
                ":receipt": {
                    "planId": plan_id,
                    "revision": revision,
                    "digest": digest,
                    "reviewerId": reviewer_id,
                    "decision": decision,
                    "recordedAt": datetime.now(UTC).isoformat(),
                }
            },
        )
    except table.meta.client.exceptions.ConditionalCheckFailedException:
        # A denied reviewer learns nothing about the current revision or receipt.
        return False
    return True
