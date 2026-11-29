from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from hashlib import sha256
from threading import Barrier
from uuid import uuid4

import boto3
import pytest

from ambient_cell.platform.plan_decisions import record_plan_decision


def open_table(endpoint, name):
    return boto3.Session().resource("dynamodb", endpoint_url=endpoint).Table(name)


@pytest.fixture
def pending_plan(local_only):
    name = f"contract-plans-{uuid4().hex[:12]}"
    ddb = boto3.Session().resource("dynamodb", endpoint_url=local_only)
    table = ddb.create_table(
        TableName=name,
        KeySchema=[{"AttributeName": "planId", "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": "planId", "AttributeType": "S"}],
        BillingMode="PAY_PER_REQUEST",
    )
    table.wait_until_exists()
    summary = "Verify the sandbox report"
    request = {
        "plan_id": "plan-1",
        "revision": "revision-2",
        "digest": sha256(summary.encode()).hexdigest(),
        "reviewer_id": "eligible-reviewer",
    }
    table.put_item(
        Item={
            "planId": request["plan_id"],
            "revision": request["revision"],
            "digest": request["digest"],
            "reviewerId": request["reviewer_id"],
            "summary": summary,
        },
        ConditionExpression="attribute_not_exists(planId)",
    )
    yield table, request
    table.delete()


def read_plan(table, request):
    return table.get_item(Key={"planId": request["plan_id"]}, ConsistentRead=True).get("Item")


@pytest.mark.parametrize("decision", ["approve", "request_changes"])
def test_persists_one_exact_plan_decision_with_server_time(local_only, pending_plan, decision):
    table, request = pending_plan
    started = datetime.now(UTC)
    assert record_plan_decision(table, **request, decision=decision)
    after_write = datetime.now(UTC)

    fresh = open_table(local_only, table.name)
    final = read_plan(fresh, request)
    receipt = final["decisionReceipt"]
    assert {
        "planId": request["plan_id"],
        "revision": request["revision"],
        "digest": request["digest"],
        "reviewerId": request["reviewer_id"],
        "decision": decision,
    } == {key: value for key, value in receipt.items() if key != "recordedAt"}
    assert started <= datetime.fromisoformat(receipt["recordedAt"]) <= after_write
    assert final["summary"] == "Verify the sandbox report"
    if decision == "approve":
        assert final["dispatchIntent"] == {
            key: receipt[key] for key in ("planId", "revision", "digest", "recordedAt")
        }
    else:
        assert "dispatchIntent" not in final

    assert not record_plan_decision(fresh, **request, decision=decision)
    assert read_plan(fresh, request) == final


def test_denies_ineligible_and_stale_requests_before_recording(pending_plan):
    table, request = pending_plan
    for invalid in (
        {"reviewer_id": "ineligible-reviewer"},
        {"revision": "stale-revision"},
        {"digest": "0" * 64},
        {"plan_id": "missing-plan"},
    ):
        attempt = {**request, **invalid}
        assert not record_plan_decision(table, **attempt, decision="approve")
    with pytest.raises(ValueError, match="Unsupported plan decision"):
        record_plan_decision(table, **request, decision="dispatch")
    with pytest.raises(ValueError, match="Plan digest"):
        record_plan_decision(table, **{**request, "digest": ""}, decision="approve")
    assert "decisionReceipt" not in read_plan(table, request)
    assert "dispatchIntent" not in read_plan(table, request)
    assert read_plan(table, {**request, "plan_id": "missing-plan"}) is None


def test_concurrent_decisions_have_one_winner(local_only, pending_plan):
    table, request = pending_plan
    barrier = Barrier(2, timeout=10)

    def submit(decision):
        isolated = open_table(local_only, table.name)
        barrier.wait()
        return decision, record_plan_decision(isolated, **request, decision=decision)

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(submit, ["approve", "request_changes"]))
    winners = [decision for decision, accepted in outcomes if accepted]
    assert len(winners) == 1
    final = read_plan(table, request)
    assert final["decisionReceipt"]["decision"] == winners[0]
    assert ("dispatchIntent" in final) == (winners[0] == "approve")
