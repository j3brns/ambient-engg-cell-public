from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from hashlib import sha256
from threading import Barrier
from uuid import uuid4

import boto3
import pytest

from ambient_cell.platform.plan_decisions import record_plan_decision
from ambient_cell.platform.plan_dispatch import materialize_plan_work

PLAN_ARTIFACT = b'{"steps":["Verify the sandbox report"]}'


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
        "digest": sha256(PLAN_ARTIFACT).hexdigest(),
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


@pytest.fixture
def plan_work(local_only, pending_plan):
    plan, request = pending_plan
    name = f"contract-plan-work-{uuid4().hex[:12]}"
    ddb = boto3.Session().resource("dynamodb", endpoint_url=local_only)
    work = ddb.create_table(
        TableName=name,
        KeySchema=[{"AttributeName": "workId", "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": "workId", "AttributeType": "S"}],
        BillingMode="PAY_PER_REQUEST",
    )
    work.wait_until_exists()
    assert record_plan_decision(plan, **request, decision="approve")
    intent = read_plan(plan, request)["dispatchIntent"]
    yield plan, work, request, intent
    work.delete()


def consume(client, plan, work, intent, artifact=PLAN_ARTIFACT):
    return materialize_plan_work(
        client,
        plan_table=plan.name,
        work_table=work.name,
        intent=intent,
        artifact=artifact,
    )


@pytest.mark.parametrize("artifact", [b"", PLAN_ARTIFACT + b"\n", b'{"steps":["Changed"]}'])
def test_unapproved_artifact_bytes_leave_the_intent_unconsumed(plan_work, artifact):
    plan, work, request, intent = plan_work
    client = boto3.Session().client("dynamodb")
    with pytest.raises(ValueError, match="artifact does not match"):
        consume(client, plan, work, intent, artifact=artifact)
    assert work.scan(ConsistentRead=True)["Count"] == 0
    current = read_plan(plan, request)
    assert current["dispatchIntent"] == intent
    assert "dispatchReceipt" not in current
    assert consume(client, plan, work, intent) is not None


@pytest.mark.parametrize(
    "artifact",
    [
        b"{}",
        b'{"steps":["review"],"reviewerId":"injected"}',
        b'{"steps":["review"],"steps":["duplicate"]}',
        b'{"steps":["   "]}',
        b'{"steps":[{"command":"unexpected"}]}',
        b'{"steps":["' + b"x" * 513 + b'"]}',
        b'{"steps":[' + b",".join([b'"review"'] * 17) + b"]}",
        b'{"steps":["\xff"]}',
        rb'{"steps":["\ud800"]}',
    ],
)
def test_matching_digest_with_invalid_schema_is_never_materialized(plan_work, artifact):
    plan, work, request, intent = plan_work
    digest = sha256(artifact).hexdigest()
    intent = {**intent, "digest": digest}
    approval = {**read_plan(plan, request)["decisionReceipt"], "digest": digest}
    plan.update_item(
        Key={"planId": request["plan_id"]},
        UpdateExpression="SET #digest = :digest, dispatchIntent = :intent, decisionReceipt = :approval",
        ExpressionAttributeNames={"#digest": "digest"},
        ExpressionAttributeValues={":digest": digest, ":intent": intent, ":approval": approval},
    )
    with pytest.raises(ValueError, match="invalid schema"):
        consume(boto3.Session().client("dynamodb"), plan, work, intent, artifact=artifact)
    assert read_plan(plan, request)["dispatchIntent"] == intent
    assert "dispatchReceipt" not in read_plan(plan, request)
    assert work.scan(ConsistentRead=True)["Count"] == 0


def test_materialization_records_one_pending_work_item_and_receipt(local_only, plan_work):
    plan, work, request, intent = plan_work
    initial = read_plan(plan, request)
    started = datetime.now(UTC)
    receipt = consume(boto3.Session().client("dynamodb"), plan, work, intent)
    assert started <= datetime.fromisoformat(receipt["recordedAt"]) <= datetime.now(UTC)
    assert {key: receipt[key] for key in ("planId", "revision", "digest")} == {
        key: intent[key] for key in ("planId", "revision", "digest")
    }
    assert receipt["intentRecordedAt"] == intent["recordedAt"]
    assert read_plan(open_table(local_only, plan.name), request) == {
        **initial,
        "dispatchReceipt": receipt,
    }
    fresh_work = open_table(local_only, work.name)
    assert fresh_work.get_item(Key={"workId": receipt["workId"]}, ConsistentRead=True)["Item"] == {
        **receipt,
        "state": "pending",
    }
    assert consume(boto3.Session().client("dynamodb"), plan, work, intent) is None
    assert fresh_work.scan(ConsistentRead=True)["Count"] == 1
    assert read_plan(plan, request)["dispatchReceipt"] == receipt


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("dispatchIntent.#revision", "unapproved-revision"),
        ("#revision", "current-other-revision"),
        ("decisionReceipt.#digest", "0" * 64),
        ("decisionReceipt.#decision", "request_changes"),
    ],
)
def test_mismatched_plan_intent_or_decision_has_no_durable_effect(plan_work, path, value):
    plan, work, request, intent = plan_work
    names = {"#revision": "revision", "#digest": "digest", "#decision": "decision"}
    alias = path.split(".")[-1]
    plan.update_item(
        Key={"planId": request["plan_id"]},
        UpdateExpression=f"SET {path} = :value",
        ExpressionAttributeNames={alias: names[alias]},
        ExpressionAttributeValues={":value": value},
    )
    assert consume(boto3.Session().client("dynamodb"), plan, work, intent) is None
    assert work.scan(ConsistentRead=True)["Count"] == 0
    assert "dispatchReceipt" not in read_plan(plan, request)


def test_existing_work_record_does_not_consume_intent(plan_work):
    plan, work, request, intent = plan_work
    receipt = consume(boto3.Session().client("dynamodb"), plan, work, intent)
    # Simulate a conflicting work row with no matching plan consumption receipt.
    plan.update_item(Key={"planId": request["plan_id"]}, UpdateExpression="REMOVE dispatchReceipt")
    assert consume(boto3.Session().client("dynamodb"), plan, work, intent) is None
    assert "dispatchReceipt" not in read_plan(plan, request)
    assert work.scan(ConsistentRead=True)["Items"] == [{**receipt, "state": "pending"}]


def test_concurrent_materialization_has_one_winner(local_only, plan_work):
    plan, work, request, intent = plan_work
    barrier = Barrier(2, timeout=10)

    def submit(_):
        client = boto3.Session().client("dynamodb", endpoint_url=local_only)
        barrier.wait()
        try:
            return consume(client, plan, work, intent)
        except client.exceptions.TransactionCanceledException as exc:
            # Contention can return a retryable transaction conflict before the loser reads state.
            reasons = {reason.get("Code") for reason in exc.response.get("CancellationReasons", [])}
            assert reasons <= {"None", "TransactionConflict"} and "TransactionConflict" in reasons
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(submit, range(2)))
    winners = [outcome for outcome in outcomes if outcome is not None]
    assert len(winners) == 1
    assert consume(boto3.Session().client("dynamodb"), plan, work, intent) is None
    assert read_plan(plan, request)["dispatchReceipt"] == winners[0]
    assert work.scan(ConsistentRead=True)["Items"] == [{**winners[0], "state": "pending"}]


def test_lost_transaction_acknowledgement_is_safe_to_reconcile(plan_work):
    plan, work, request, intent = plan_work
    client = boto3.Session().client("dynamodb")

    class LostAcknowledgement:
        exceptions = client.exceptions

        def transact_write_items(self, **kwargs):
            client.transact_write_items(**kwargs)
            raise TimeoutError("transaction acknowledgement lost")

    with pytest.raises(TimeoutError, match="acknowledgement lost"):
        consume(LostAcknowledgement(), plan, work, intent)

    assert consume(client, plan, work, intent) is None
    receipt = read_plan(plan, request)["dispatchReceipt"]
    assert receipt["intentRecordedAt"] == intent["recordedAt"]
    assert work.scan(ConsistentRead=True)["Items"] == [{**receipt, "state": "pending"}]
