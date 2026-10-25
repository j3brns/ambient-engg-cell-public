"""Mock-only regression checks for scheduler claims and S3 signal delivery."""

import importlib
from unittest.mock import Mock

import pytest
from botocore.exceptions import ClientError


def conditional_failure():
    return ClientError({"Error": {"Code": "ConditionalCheckFailedException"}}, "UpdateItem")


def test_due_query_paginates_empty_filtered_page(monkeypatch):
    scheduler = importlib.import_module("ambient_cell.platform.scheduler")
    table = Mock()
    table.query.side_effect = [
        {"Items": [], "LastEvaluatedKey": {"jobId": "a"}},
        {"Items": [{"jobId": "b"}]},
    ]
    monkeypatch.setattr(scheduler, "task_table", table)
    assert scheduler.find_due_tasks("2026") == [{"jobId": "b"}]
    assert table.query.call_args.kwargs["ExclusiveStartKey"] == {"jobId": "a"}
    table.query.side_effect = RuntimeError("unavailable")
    assert scheduler.handler({}, None)["statusCode"] == 500


@pytest.mark.parametrize("failure", [conditional_failure(), RuntimeError("unavailable")])
def test_scheduler_claim_failure_never_sends_or_resets(monkeypatch, failure):
    scheduler = importlib.import_module("ambient_cell.platform.scheduler")
    table, queue = Mock(), Mock()
    table.update_item.side_effect = failure
    monkeypatch.setattr(scheduler, "task_table", table)
    monkeypatch.setattr(scheduler, "sqs_client", queue)
    monkeypatch.setattr(scheduler, "JOB_EXECUTION_QUEUE_URL", "queue")
    job = {"jobId": "j", "status": "idle", "nextRun": "2025"}
    if isinstance(failure, ClientError):
        assert scheduler.process_due_task(job, "2026")["status"] == "skipped"
    else:
        with pytest.raises(RuntimeError):
            scheduler.process_due_task(job, "2026")
    queue.send_message.assert_not_called()
    assert table.update_item.call_count == 1
    args = table.update_item.call_args.kwargs
    assert args["ExpressionAttributeValues"][":expected"] == "2025"
    assert "schedule.enabled = :enabled" in args["ConditionExpression"]


def test_scheduler_failure_after_enqueue_does_not_release_claim(monkeypatch):
    scheduler = importlib.import_module("ambient_cell.platform.scheduler")
    table, queue = Mock(), Mock()
    monkeypatch.setattr(scheduler, "task_table", table)
    monkeypatch.setattr(scheduler, "sqs_client", queue)
    monkeypatch.setattr(scheduler, "JOB_EXECUTION_QUEUE_URL", "queue")
    monkeypatch.setattr(scheduler, "update_next_run", Mock(side_effect=RuntimeError("unavailable")))
    job = {"jobId": "j", "status": "idle", "nextRun": "2025", "schedule": {"type": "recurring"}}
    with pytest.raises(RuntimeError):
        scheduler.process_due_task(job, "2026")
    queue.send_message.assert_called_once()
    assert table.update_item.call_count == 1


def test_scheduler_enqueue_failure_releases_only_matching_claim(monkeypatch):
    scheduler = importlib.import_module("ambient_cell.platform.scheduler")
    table, queue = Mock(), Mock()
    queue.send_message.side_effect = RuntimeError("queue unavailable")
    monkeypatch.setattr(scheduler, "task_table", table)
    monkeypatch.setattr(scheduler, "sqs_client", queue)
    monkeypatch.setattr(scheduler, "JOB_EXECUTION_QUEUE_URL", "queue")
    with pytest.raises(RuntimeError):
        scheduler.process_due_task(
            {"jobId": "j", "status": "interrupted", "nextRun": "2025"}, "2026"
        )
    release = table.update_item.call_args.kwargs
    assert "schedulerClaim = :claim" in release["ConditionExpression"]
    assert release["ExpressionAttributeValues"][":previous"] == "interrupted"


def test_s3_decodes_key_and_reads_all_signal_pages(monkeypatch):
    signal = importlib.import_module("ambient_cell.platform.signal_processor")
    table = Mock()
    matching = {
        "signalId": "s",
        "enabled": True,
        "configuration": {"bucketName": "b", "prefix": "a b/", "suffix": "+.txt"},
    }
    table.query.side_effect = [
        {"Items": [], "LastEvaluatedKey": {"signalId": "before"}},
        {"Items": [matching]},
    ]
    table.get_item.return_value = {"Item": matching}
    monkeypatch.setattr(signal.dynamodb, "Table", Mock(return_value=table))
    create = Mock(return_value={"jobId": "j"})
    stats = Mock()
    monkeypatch.setattr(signal, "create_task_for_signal", create)
    monkeypatch.setattr(signal, "update_signal_stats", stats)
    response = signal.process_s3_signal(
        {
            "Records": [
                {
                    "eventSource": "aws:s3",
                    "s3": {"bucket": {"name": "b"}, "object": {"key": "a+b/x%2B.txt"}},
                }
            ]
        }
    )
    assert response["statusCode"] == 200
    assert create.call_args.args[1]["key"] == "a b/x+.txt"
    assert table.query.call_args.kwargs["ExclusiveStartKey"] == {"signalId": "before"}
    stats.assert_not_called()  # Stats belong inside the idempotent creation boundary.


def test_idempotent_replay_does_not_increment_stats(monkeypatch):
    signal = importlib.import_module("ambient_cell.platform.signal_processor")
    cache = {}

    def fake_idempotent(**kwargs):
        def decorate(fn):
            def invoke(*, request):
                key = request["idempotency_key"]
                if key not in cache:
                    cache[key] = fn(request=request)
                return cache[key]

            return invoke

        return decorate

    table = Mock()
    monkeypatch.setattr(signal.dynamodb, "Table", Mock(return_value=table))
    monkeypatch.setattr(signal, "_idempotency_layer", object())
    monkeypatch.setattr(signal, "idempotent_function", fake_idempotent)
    stats = Mock()
    monkeypatch.setattr(signal, "update_signal_stats", stats)
    row = {
        "signalId": "s",
        "signalType": "s3_file_upload",
        "signalName": "upload",
        "userId": "u",
        "agentId": "a",
    }
    payload = {"bucket": "b", "key": "key", "eventTime": "now"}
    first = signal.create_task_for_signal(row, payload)
    assert signal.create_task_for_signal(row, payload) == first
    table.put_item.assert_called_once()
    stats.assert_called_once_with("s")
