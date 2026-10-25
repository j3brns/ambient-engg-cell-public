"""Offline regression evidence for queue failure and persistence boundaries."""

import copy
import json
from unittest.mock import Mock

import pytest


@pytest.fixture
def worker(monkeypatch):
    from job_execution import worker

    job = {"jobId": "j", "agentId": "a", "sessionId": "s", "prompt": "hello"}
    table = Mock()
    table.get_item.side_effect = lambda **kwargs: {"Item": copy.deepcopy(job)}

    checkpoints = {}
    monkeypatch.setattr(
        worker.checkpoint_store,
        "load",
        Mock(side_effect=lambda key: copy.deepcopy(checkpoints.get(key))),
    )
    monkeypatch.setattr(
        worker.checkpoint_store,
        "save",
        Mock(side_effect=lambda key, value: checkpoints.update({key: copy.deepcopy(value)})),
    )
    worker._test_checkpoints = checkpoints

    def claim(snapshot, message_id):
        if snapshot.get("executionOwner") != job.get("executionOwner"):
            return False
        job["executionOwner"] = message_id
        return True

    monkeypatch.setattr(worker, "claim_execution", Mock(side_effect=claim))
    monkeypatch.setattr(worker, "publish_execution", Mock(return_value=True))
    monkeypatch.setattr(worker, "task_table", table)
    for name in (
        "save_conversation_turn",
        "append_execution_log",
        "update_task_status",
        "update_task_field",
    ):
        monkeypatch.setattr(worker, name, Mock())
    monkeypatch.setattr(worker, "agent_table", Mock())
    worker.agent_table.get_item.return_value = {"Item": {"agentArn": "arn"}}
    monkeypatch.setattr(worker, "load_conversation_context", Mock(return_value=""))
    monkeypatch.setattr(worker, "invoke_agent", Mock(return_value={}))
    monkeypatch.setattr(
        worker, "parse_agent_response", Mock(return_value=("answer", "completed", False))
    )
    return worker, job


def event():
    return {"Records": [{"messageId": "m", "body": json.dumps({"jobId": "j"})}]}


def test_transport_failure_is_partial_batch_failure(worker):
    w, _ = worker
    w.invoke_agent.side_effect = OSError("transport")
    assert w.handle_sqs_batch(event(), None) == {"batchItemFailures": [{"itemIdentifier": "m"}]}
    w.save_conversation_turn.assert_not_called()


@pytest.mark.parametrize(
    "status,human", [("completed", False), ("interrupted", True), ("error", False)]
)
def test_business_responses_ack_after_persistence(worker, status, human):
    w, _ = worker
    w.parse_agent_response.return_value = ("answer", status, human)
    assert w.handle_sqs_batch(event(), None) == {"batchItemFailures": []}
    assert w.publish_execution.call_args.args[2] == status


def test_persistence_retry_reuses_checkpoint(worker):
    w, _ = worker
    w.save_conversation_turn.side_effect = [OSError("database"), None]
    assert w.handle_sqs_batch(event(), None)["batchItemFailures"]
    assert w.handle_sqs_batch(event(), None) == {"batchItemFailures": []}
    w.invoke_agent.assert_called_once()
    assert w.save_conversation_turn.call_args.kwargs["turn_id"] == "m"


@pytest.mark.parametrize("checkpoint", ["bad", {}, {"identity": "stale"}])
def test_malformed_or_stale_checkpoint_does_not_invoke(worker, checkpoint):
    w, job = worker
    w._test_checkpoints["m"] = checkpoint
    assert w.handle_sqs_batch(event(), None)["batchItemFailures"]
    w.invoke_agent.assert_not_called()


def test_checkpoint_write_failure_is_not_acknowledged(worker):
    w, _ = worker
    w.checkpoint_store.save.side_effect = OSError("checkpoint unavailable")
    assert w.handle_sqs_batch(event(), None)["batchItemFailures"]
    w.invoke_agent.assert_called_once()
    w.save_conversation_turn.assert_not_called()


def test_direct_call_without_message_id_does_not_checkpoint(worker):
    w, job = worker
    assert w._execute_task(job, None, None)["status"] == "completed"
    w.task_table.update_item.assert_not_called()


@pytest.mark.parametrize(
    "function,args",
    [
        ("update_task_status", ("j", "completed")),
        ("update_task_field", ("j", "finalResult", "answer")),
        ("append_execution_log", ("j", "info", "hello")),
    ],
)
def test_status_storage_failures_propagate(monkeypatch, function, args):
    from job_execution import status

    table = Mock()
    table.update_item.side_effect = OSError("database")
    monkeypatch.setattr(status, "task_table", table)
    with pytest.raises(OSError):
        getattr(status, function)(*args)


@pytest.mark.parametrize(
    "function,args",
    [
        ("load_conversation_context", ("s", "a")),
        ("append_human_turn", ("s", "a", "human")),
        ("save_conversation_turn", ("s", "a", "human", "answer")),
    ],
)
def test_conversation_read_failures_propagate(monkeypatch, function, args):
    from job_execution import conversation_store as store

    table = Mock()
    table.get_item.side_effect = OSError("database")
    monkeypatch.setattr(store, "conversation_table", table)
    with pytest.raises(OSError):
        getattr(store, function)(*args)


def test_short_session_ids_are_stable_and_distinct():
    from job_execution.agent_client import build_invocation_session_id

    assert build_invocation_session_id("short") == build_invocation_session_id("short")
    assert build_invocation_session_id("short") != build_invocation_session_id("other")
    assert len(build_invocation_session_id("a" * 32)) == 33


def test_status_failure_retries_persistence_without_invocation(worker):
    w, _ = worker
    w.publish_execution.side_effect = [OSError("database"), True]
    assert w.handle_sqs_batch(event(), None)["batchItemFailures"]
    assert w.handle_sqs_batch(event(), None) == {"batchItemFailures": []}
    w.invoke_agent.assert_called_once()


def test_conversation_write_failure_propagates(monkeypatch):
    from job_execution import conversation_store as store

    table = Mock()
    table.get_item.return_value = {}
    monkeypatch.setattr(store, "commit_conversation", Mock(side_effect=OSError("transaction")))
    monkeypatch.setattr(store, "conversation_table", table)
    with pytest.raises(OSError):
        store.save_conversation_turn("s", "a", "human", "answer", turn_id="m")


def test_retry_after_committed_conversation_skips_append(worker):
    w, _ = worker
    w.publish_execution.side_effect = OSError("status")
    assert w.handle_sqs_batch(event(), None)["batchItemFailures"]
    w._test_checkpoints["m"]["conversationSaved"] = True
    w.publish_execution.side_effect = None
    assert not w.handle_sqs_batch(event(), None)["batchItemFailures"]
    w.invoke_agent.assert_called_once()
    w.save_conversation_turn.assert_called_once()


def test_queue_record_requires_message_id(worker):
    w, _ = worker
    with pytest.raises(ValueError, match="messageId"):
        w.handle_sqs_batch({"Records": [{"body": "{}"}]}, None)
    w.invoke_agent.assert_not_called()


@pytest.mark.parametrize("conversation_saved", [True, False])
def test_late_interrupted_checkpoint_cannot_overwrite_newer_completed_turn(
    worker, conversation_saved
):
    w, job = worker
    w.parse_agent_response.return_value = ("question", "interrupted", True)
    assert not w.handle_sqs_batch(event(), None)["batchItemFailures"]
    w._test_checkpoints["m"]["conversationSaved"] = conversation_saved
    newer = {
        "Records": [{"messageId": "m2", "body": json.dumps({"jobId": "j", "humanResponse": "yes"})}]
    }
    w.parse_agent_response.return_value = ("finished", "completed", False)
    assert not w.handle_sqs_batch(newer, None)["batchItemFailures"]
    assert job["executionOwner"] == "m2"
    before = w.publish_execution.call_count
    assert not w.handle_sqs_batch(event(), None)["batchItemFailures"]
    assert w.publish_execution.call_count == before
    assert w.publish_execution.call_args.args == ("j", "m2", "completed", "finished")
    assert w.invoke_agent.call_count == 2


def test_new_owner_between_conversation_and_publish_is_not_overwritten(worker):
    w, job = worker

    def interleave(*args, **kwargs):
        job["executionOwner"] = "m2"

    w.save_conversation_turn.side_effect = interleave
    w.publish_execution.side_effect = lambda job_id, message_id, *_: (
        job["executionOwner"] == message_id
    )
    assert not w.handle_sqs_batch(event(), None)["batchItemFailures"]
    assert job["executionOwner"] == "m2"
    w.update_task_status.assert_not_called()
    w.update_task_field.assert_not_called()


def test_changed_owner_blocks_stale_claim_before_invocation(worker):
    w, _ = worker
    w.claim_execution.side_effect = None
    w.claim_execution.return_value = False
    assert w.handle_sqs_batch(event(), None)["batchItemFailures"]
    w.invoke_agent.assert_not_called()
