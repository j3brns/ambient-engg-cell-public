"""Mock-only persistence request and failure-boundary tests."""

from unittest.mock import Mock

import pytest


@pytest.fixture
def store(monkeypatch):
    from ambient_cell.platform.job_execution import checkpoint_store as store

    monkeypatch.setattr(store, "IDEMPOTENCY_TABLE", "checkpoints")
    monkeypatch.setattr(store, "dynamodb", Mock())
    monkeypatch.setattr(store, "dynamodb_transaction_client", Mock())
    return store


def test_missing_configuration_fails_before_execution(store, monkeypatch):
    monkeypatch.setattr(store, "IDEMPOTENCY_TABLE", "")
    with pytest.raises(RuntimeError, match="IDEMPOTENCY_TABLE"):
        store.load("message")
    store.dynamodb.Table.assert_not_called()


def test_checkpoint_has_namespace_ttl_and_conditional_create(store, monkeypatch):
    monkeypatch.setattr(store.time, "time", lambda: 100)
    store.save("message", {"text": "answer"})
    request = store.dynamodb.Table.return_value.put_item.call_args.kwargs
    assert request["Item"]["id"].startswith("job-result#")
    assert request["Item"]["expiration"] == 100 + 17 * 86400
    assert request["Item"]["conversationSaved"] is False
    assert request["ConditionExpression"] == "attribute_not_exists(id)"


def test_checkpoint_reads_consistently(store):
    store.load("message")
    assert store.dynamodb.Table.return_value.get_item.call_args.kwargs["ConsistentRead"] is True


def test_oversize_checkpoint_fails_without_truncation(store):
    with pytest.raises(ValueError, match="size limit"):
        store.save("message", {"text": "x" * store.MAX_RESULT_BYTES})
    store.dynamodb.Table.return_value.put_item.assert_not_called()


def test_atomic_conversation_and_checkpoint_progress(store):
    store.commit_conversation(
        "message",
        {
            "Key": {"sessionId": "s"},
            "UpdateExpression": "SET messages = :messages",
            "ExpressionAttributeValues": {":messages": [{"content": "answer"}]},
        },
        job_id="j",
    )
    writes = store.dynamodb_transaction_client.transact_write_items.call_args.kwargs[
        "TransactItems"
    ]
    assert len(writes) == 3
    assert writes[0]["Update"]["Key"] == {"sessionId": {"S": "s"}}
    assert writes[1]["Update"]["ConditionExpression"] == "conversationSaved = :no"
    assert writes[1]["Update"]["UpdateExpression"] == "SET conversationSaved = :yes"


def test_transaction_failure_propagates(store):
    store.dynamodb_transaction_client.transact_write_items.side_effect = OSError(
        "ambiguous transaction"
    )
    with pytest.raises(OSError):
        store.commit_conversation(
            "message",
            {
                "Key": {"sessionId": "s"},
                "UpdateExpression": "SET messages = :m",
                "ExpressionAttributeValues": {":m": []},
            },
            job_id="j",
        )


def test_conversation_transaction_requires_current_job_owner(store):
    store.commit_conversation(
        "m1",
        {
            "Key": {"sessionId": "s"},
            "UpdateExpression": "SET messages = :m",
            "ExpressionAttributeValues": {":m": []},
        },
        job_id="j",
    )
    writes = store.dynamodb_transaction_client.transact_write_items.call_args.kwargs[
        "TransactItems"
    ]
    check = writes[2]["ConditionCheck"]
    assert check["Key"] == {"jobId": {"S": "j"}}
    assert check["ConditionExpression"] == "executionOwner = :owner"
    assert check["ExpressionAttributeValues"][":owner"] == {"S": "m1"}


def test_marked_conversation_initializes_only_inside_admission_transaction(store, monkeypatch):
    from ambient_cell.platform.job_execution import conversation_store

    table = Mock()
    table.get_item.return_value = {}
    monkeypatch.setattr(conversation_store, "conversation_table", table)
    conversation_store.save_conversation_turn(
        "s",
        "a",
        "question",
        "answer",
        user_id="u",
        turn_id="m1",
        job_id="j",
        admission_id="current-admission",
    )
    table.put_item.assert_not_called()
    table.update_item.assert_not_called()
    append, progress, job = store.dynamodb_transaction_client.transact_write_items.call_args.kwargs[
        "TransactItems"
    ]
    assert "if_not_exists(agentId, :agent)" in append["Update"]["UpdateExpression"]
    assert "if_not_exists(userId, :user)" in append["Update"]["UpdateExpression"]
    assert progress["Update"]["ConditionExpression"] == "conversationSaved = :no"
    check = job["ConditionCheck"]
    assert check["ConditionExpression"] == (
        "executionOwner = :owner AND handoverDelivery.admissionId = :admission"
        " AND handoverDelivery.executionMessageId = :owner"
    )
    assert check["ExpressionAttributeValues"] == {
        ":admission": {"S": "current-admission"},
        ":owner": {"S": "m1"},
    }


def test_invocation_admission_conflict_requires_reconciliation(store):
    from botocore.exceptions import ClientError

    table = store.dynamodb.Table.return_value
    assert store.begin("message", "identity") is True
    record = table.put_item.call_args.kwargs
    assert record["Item"]["id"].startswith("job-invocation#")
    assert "identity" in record["Item"] and record["Item"]["state"] == "invoking"
    table.put_item.side_effect = ClientError(
        {"Error": {"Code": "ConditionalCheckFailedException"}}, "PutItem"
    )
    assert store.begin("message", "identity") is False
    table.put_item.side_effect = OSError("unknown write outcome")
    with pytest.raises(OSError):
        store.begin("message", "identity")
