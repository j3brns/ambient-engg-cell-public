"""Input, provisioning, logging and capacity regressions using explicit effects."""

import json
from unittest.mock import Mock

import pytest
from botocore.exceptions import ClientError

from ambient_cell.platform.signal_api_service import SignalService


@pytest.fixture
def signal():
    table, database, notifications = Mock(), Mock(), Mock()
    database.Table.return_value = table
    table.get_item.return_value = {"Item": {"userId": "u"}}
    return (
        SignalService(database, "signals", "agents", "uploads", notifications),
        table,
        notifications,
    )


def request(body):
    return {
        "body": json.dumps(body),
        "pathParameters": {"signalId": "s"},
        "requestContext": {"authorizer": {"claims": {"sub": "u"}}},
    }


def body(**fields):
    return {
        "signalName": "signal",
        "signalType": "s3_file_upload",
        "agentId": "a",
        "configuration": {"bucketName": "uploads"},
        **fields,
    }


@pytest.mark.parametrize("field", ["autoExecute", "enabled"])
@pytest.mark.parametrize("value", ["false", "true", 0, 1, None, [], {}])
@pytest.mark.parametrize("operation", ["create_signal", "update_signal"])
def test_nonboolean_execution_controls_rejected_before_any_storage(signal, field, value, operation):
    service, table, notifications = signal
    result = getattr(service, operation)(request(body(**{field: value})))
    assert result["statusCode"] == 400
    table.get_item.assert_not_called()
    table.put_item.assert_not_called()
    table.update_item.assert_not_called()
    notifications.create_s3_trigger.assert_not_called()


@pytest.mark.parametrize("value", [[], None, "text", 1, True])
def test_signal_nonobject_body_is_a_client_error(signal, value):
    service, table, _ = signal
    assert service.create_signal(request(value))["statusCode"] == 400
    table.put_item.assert_not_called()


def test_notification_failure_retains_disabled_reconcilable_record(signal):
    service, table, notifications = signal
    notifications.create_s3_trigger.side_effect = OSError("provider secret should not leak")
    result = service.create_signal(request(body()))
    assert result["statusCode"] == 503
    stored = table.put_item.call_args.kwargs["Item"]
    assert stored["enabled"] is False and stored["desiredEnabled"] is True
    assert stored["provisioningState"] == "pending"
    assert json.loads(result["body"])["signalId"] == stored["signalId"]
    assert "secret" not in result["body"]
    table.update_item.assert_not_called()


def test_signal_enabled_only_after_notification_success(signal):
    service, table, notifications = signal
    observed = []
    table.put_item.side_effect = lambda **kw: observed.append(("put", kw["Item"]["enabled"]))
    notifications.create_s3_trigger.side_effect = lambda item: observed.append(
        ("notify", item["enabled"])
    )
    table.update_item.side_effect = lambda **kw: observed.append(
        ("activate", kw["ExpressionAttributeValues"][":yes"])
    )
    result = service.create_signal(request(body()))
    assert result["statusCode"] == 201
    assert observed == [("put", False), ("notify", False), ("activate", True)]
    assert json.loads(result["body"])["provisioningState"] == "active"


def test_notification_retry_uses_existing_disabled_signal(signal):
    service, table, notifications = signal
    table.get_item.return_value = {
        "Item": {
            **body(),
            "signalId": "s",
            "userId": "u",
            "enabled": False,
            "provisioningState": "pending",
        }
    }
    table.update_item.return_value = {"Attributes": {"signalId": "s", "enabled": True}}
    assert service.update_signal(request({"enabled": True}))["statusCode"] == 200
    table.put_item.assert_not_called()
    notifications.create_s3_trigger.assert_called_once()
    assert table.update_item.call_args_list[0].kwargs["ExpressionAttributeValues"][":no"] is False


def test_listing_fails_on_storage_outage_and_reads_all_pages(signal):
    service, table, _ = signal
    table.query.side_effect = ClientError({"Error": {"Code": "AccessDenied"}}, "Query")
    assert service.list_signals(request({}))["statusCode"] == 500
    table.query.side_effect = [
        {"Items": [], "LastEvaluatedKey": {"signalId": "before"}},
        {"Items": [{"signalId": "s"}]},
    ]
    result = service.list_signals(request({}))
    assert json.loads(result["body"])["signals"] == [{"signalId": "s"}]


def test_eventually_consistent_gsi_cannot_enable_pending_signal():
    from ambient_cell.platform.signal_matching import find_matching_signals

    table = Mock()
    candidate = {"signalId": "s", "enabled": True, "configuration": {"bucketName": "uploads"}}
    table.query.return_value = {"Items": [candidate]}
    table.get_item.return_value = {
        "Item": {**candidate, "enabled": False, "provisioningState": "pending"}
    }
    assert find_matching_signals(table, "uploads", "x.txt") == []
    assert table.get_item.call_args.kwargs["ConsistentRead"] is True


def test_message_capacity_is_bounded_without_truncation():
    from ambient_cell.platform.conversation_limits import bounded_append

    base = {"ExpressionAttributeValues": {":turn": [{"content": "ok"}]}}
    result = bounded_append(base)
    assert result["ExpressionAttributeValues"][":remaining_messages"] == 15
    assert ":remaining_messages" not in base["ExpressionAttributeValues"]
    assert "size(messages)" in result["ConditionExpression"]
    for content in ["x" * 16385, "é" * 8193]:
        with pytest.raises(ValueError, match="UTF-8"):
            bounded_append({"ExpressionAttributeValues": {":turn": [{"content": content}]}})
    with pytest.raises(ValueError, match="sixteen"):
        bounded_append({"ExpressionAttributeValues": {":turn": [{"content": "x"}] * 17}})


def test_execution_log_is_bounded_in_bytes_and_entries(monkeypatch):
    from ambient_cell.platform.job_execution import status

    table = Mock()
    monkeypatch.setattr(status, "task_table", table)
    status.append_execution_log("j", "info", "é" * 2048)
    args = table.update_item.call_args.kwargs
    assert len(args["ExpressionAttributeValues"][":entry"][0]["message"].encode()) <= 1024
    assert args["ExpressionAttributeValues"][":max_logs"] == 100
    assert "size(executionLogs)" in args["ConditionExpression"]
    table.update_item.side_effect = ClientError(
        {"Error": {"Code": "ValidationException"}}, "UpdateItem"
    )
    with pytest.raises(ClientError):
        status.append_execution_log("j", "info", "message")


def test_capacity_error_is_actionable_and_storage_outages_still_propagate():
    from ambient_cell.platform.conversation_limits import ConversationLimitError, append_messages

    table = Mock()
    request = {"ExpressionAttributeValues": {":turn": [{"content": "x"}]}}
    table.update_item.side_effect = ClientError(
        {"Error": {"Code": "ConditionalCheckFailedException"}}, "UpdateItem"
    )
    with pytest.raises(ConversationLimitError, match="new session"):
        append_messages(table, request)
    table.update_item.side_effect = OSError("storage outage")
    with pytest.raises(OSError):
        append_messages(table, request)


def test_worker_logs_do_not_include_queue_body_or_exception_text(caplog):
    from datetime import datetime

    from ambient_cell.platform.job_execution.effects import (
        Checkpoints,
        Conversations,
        JobEffects,
        Jobs,
        Runtime,
    )
    from ambient_cell.platform.job_execution.worker import JobWorker

    jobs, conversations, checkpoints, runtime = [
        Mock(spec=port) for port in (Jobs, Conversations, Checkpoints, Runtime)
    ]
    instance = JobWorker(JobEffects(jobs, conversations, checkpoints, runtime, datetime.utcnow))
    response = instance.handle_sqs_batch(
        {"Records": [{"messageId": "safe-id", "body": "secret-in-malformed-json"}]}, None
    )
    assert response["batchItemFailures"]
    assert "secret-in-malformed-json" not in caplog.text
    jobs.load.assert_not_called()


def test_overlapping_narrower_s3_rule_does_not_report_provisioning_success():
    from ambient_cell.platform.signal_notifications import S3SignalNotifications

    database, s3, client = Mock(), Mock(), Mock()
    client.exceptions.ResourceConflictException = type("Conflict", (Exception,), {})
    s3.get_bucket_location.return_value = {}
    s3.get_bucket_notification_configuration.return_value = {
        "LambdaFunctionConfigurations": [
            {
                "Id": "external",
                "Events": ["s3:ObjectCreated:*"],
                "Filter": {"Key": {"FilterRules": [{"Name": "prefix", "Value": "narrow/"}]}},
            }
        ]
    }
    service = S3SignalNotifications(
        database, s3, client, "signals", "processor", "us-east-1", lambda: "123"
    )
    with pytest.raises(ValueError, match="does not cover"):
        service.create_s3_trigger(
            {
                "signalId": "s",
                "signalType": "s3_file_upload",
                "configuration": {"bucketName": "uploads"},
            }
        )
    s3.put_bucket_notification_configuration.assert_not_called()


def test_chat_human_append_reserves_space_for_the_reply(monkeypatch):
    from ambient_cell.platform import chat_management as chat

    table = Mock()
    monkeypatch.setattr(chat, "conversation_table", table)
    chat._append_conversation_turn("s", "a", "u", "human", "hello")
    assert (
        table.update_item.call_args.kwargs["ExpressionAttributeValues"][":remaining_messages"] == 14
    )


def test_full_chat_error_does_not_raise_and_retry_remote_execution(monkeypatch):
    monkeypatch.setenv("CHAT_THREADS_TABLE", "offline-threads")
    from ambient_cell.platform import chat_execution as chat
    from ambient_cell.platform.conversation_limits import ConversationLimitError

    monkeypatch.setattr(
        chat, "_append_conversation_turn", Mock(side_effect=ConversationLimitError("full"))
    )
    update = Mock()
    monkeypatch.setattr(chat, "_update_thread_status", update)
    chat._complete_thread_with_error("t", "s", "a", "Operation failed", user_id="u")
    update.assert_called_once()


@pytest.mark.parametrize("content", ["é" * 8000, "😀" * 4000], ids=["accented", "emoji"])
def test_unicode_within_utf8_budget_is_not_counted_as_escaped_metadata(content):
    from ambient_cell.platform.conversation_limits import bounded_append

    request = {"ExpressionAttributeValues": {":turn": [{"content": content}]}}
    result = bounded_append(request)
    assert result["ExpressionAttributeValues"][":turn"][0]["content"] == content


def test_content_escaping_does_not_consume_metadata_budget():
    from ambient_cell.platform.conversation_limits import bounded_append

    bounded_append({"ExpressionAttributeValues": {":turn": [{"content": "\n" * 16384}]}})
    with pytest.raises(ValueError, match="metadata"):
        bounded_append(
            {"ExpressionAttributeValues": {":turn": [{"content": "x", "extra": "x" * 1025}]}}
        )
