"""Offline regression evidence for queue failure and persistence boundaries."""

import copy
import json
from unittest.mock import Mock

import pytest


@pytest.fixture
def worker():
    from datetime import datetime

    from ambient_cell.platform.job_execution.effects import (
        Checkpoints,
        Conversations,
        JobEffects,
        Jobs,
        Runtime,
    )
    from ambient_cell.platform.job_execution.worker import JobWorker

    job = {
        "jobId": "j",
        "agentId": "a",
        "sessionId": "s",
        "prompt": "hello",
        "status": "busy",
        "updatedAt": "initial",
    }
    checkpoints = {}
    jobs = Mock(spec=Jobs)
    jobs.load.side_effect = lambda key: copy.deepcopy(job)
    jobs.load_agent.return_value = {"agentArn": "arn"}
    jobs.publish.return_value = True

    def claim(snapshot, message_id, *, admission_id=None):
        if snapshot.get("executionOwner") != job.get("executionOwner"):
            return False
        receipt = job.get("handoverDelivery", {})
        if admission_id is not None and (
            receipt.get("admissionId") != admission_id
            or receipt.get("executionMessageId") != message_id
            or job["status"] != "busy"
            or snapshot["updatedAt"] != job["updatedAt"]
        ):
            return False
        job["executionOwner"] = message_id
        return True

    jobs.claim.side_effect = claim

    def bind(job_id, admission_id, message_id):
        receipt = job.get("handoverDelivery", {})
        if (
            receipt.get("admissionId") != admission_id
            or receipt.get("executionMessageId", message_id) != message_id
        ):
            return False
        receipt["executionMessageId"] = message_id
        return True

    jobs.bind_handover.side_effect = bind
    saved = Mock(spec=Checkpoints)
    saved.load.side_effect = lambda key: copy.deepcopy(checkpoints.get(key))
    saved.save.side_effect = lambda key, value: checkpoints.update({key: copy.deepcopy(value)})
    conversations = Mock(spec=Conversations)
    conversations.context.return_value = ""
    runtime = Mock(spec=Runtime)
    runtime.invoke.return_value = ("answer", "completed", False)
    worker = JobWorker(JobEffects(jobs, conversations, saved, runtime, datetime.utcnow))
    worker._test_checkpoints = checkpoints
    return worker, job


def event():
    return {"Records": [{"messageId": "m", "body": json.dumps({"jobId": "j"})}]}


def test_transport_failure_is_partial_batch_failure(worker):
    w, _ = worker
    w.effects.runtime.invoke.side_effect = OSError("transport")
    assert w.handle_sqs_batch(event(), None) == {"batchItemFailures": [{"itemIdentifier": "m"}]}
    w.effects.conversations.save_turn.assert_not_called()


@pytest.mark.parametrize("admission_id", [None, "unvalidated", "a" * 32])
def test_queue_observation_does_not_change_execution(worker, admission_id):
    w, _ = worker
    queued = event()
    if admission_id is not None:
        queued["Records"][0]["body"] = json.dumps(
            {"jobId": "j", "handoverAdmissionId": admission_id}
        )
    w.effects.jobs.observe_handover.side_effect = OSError("receipt unavailable")

    assert w.handle_sqs_batch(queued, None) == {"batchItemFailures": []}
    w.effects.jobs.bind_handover.assert_not_called()
    w.effects.checkpoints.begin.assert_called_once()
    assert w.effects.checkpoints.begin.call_args.args[0] == "m"
    if admission_id == "a" * 32:
        w.effects.jobs.observe_handover.assert_called_once_with("j", admission_id, "m")
    else:
        w.effects.jobs.observe_handover.assert_not_called()


ADMISSION_ID = "a" * 32


def fenced_event(message_id="m", version=1):
    body = {"jobId": "j", "handoverAdmissionId": ADMISSION_ID, "handoverFenceVersion": version}
    return {"Records": [{"messageId": message_id, "body": json.dumps(body)}]}


def test_fenced_worker_executes_one_physical_message_and_recovers_same_id(worker):
    w, job = worker
    job["handoverDelivery"] = {"admissionId": ADMISSION_ID}
    w.effects.conversations.save_turn.side_effect = [OSError("database"), None]

    assert w.handle_sqs_batch(fenced_event(), None)["batchItemFailures"]
    assert w.handle_sqs_batch(fenced_event("duplicate"), None) == {"batchItemFailures": []}
    assert w.handle_sqs_batch(fenced_event(), None) == {"batchItemFailures": []}
    w.effects.runtime.invoke.assert_called_once()
    w.effects.jobs.claim.assert_called_once()
    assert w.effects.jobs.claim.call_args.kwargs == {"admission_id": ADMISSION_ID}
    assert w.effects.conversations.save_turn.call_args.kwargs["turn_id"] == "m"


@pytest.mark.parametrize("receipt", [{}, {"admissionId": "b" * 32}])
def test_fenced_worker_skips_missing_or_obsolete_admission(worker, receipt):
    w, job = worker
    job["handoverDelivery"] = receipt
    assert w.handle_sqs_batch(fenced_event(), None) == {"batchItemFailures": []}
    w.effects.checkpoints.load.assert_not_called()
    w.effects.runtime.invoke.assert_not_called()


def test_replaced_admission_fails_claim_before_invocation_marker(worker):
    w, job = worker
    job["handoverDelivery"] = {"admissionId": ADMISSION_ID}
    bind = w.effects.jobs.bind_handover.side_effect

    def bind_then_replace(*args):
        bound = bind(*args)
        job["handoverDelivery"] = {"admissionId": "b" * 32}
        return bound

    w.effects.jobs.bind_handover.side_effect = bind_then_replace
    assert w.handle_sqs_batch(fenced_event(), None)["batchItemFailures"]
    assert w.handle_sqs_batch(fenced_event(), None) == {"batchItemFailures": []}
    w.effects.checkpoints.begin.assert_not_called()
    w.effects.runtime.invoke.assert_not_called()


def test_same_id_completion_after_checkpoint_miss_cannot_regress_status(worker):
    w, job = worker
    job["handoverDelivery"] = {"admissionId": ADMISSION_ID, "executionMessageId": "m"}
    job["executionOwner"] = "m"

    def finish_after_load(_message_id):
        job.update(status="completed", updatedAt="later")
        return None

    w.effects.checkpoints.load.side_effect = finish_after_load
    assert w.handle_sqs_batch(fenced_event(), None)["batchItemFailures"]
    assert job["status"] == "completed"
    w.effects.checkpoints.begin.assert_not_called()
    w.effects.jobs.publish.assert_not_called()
    w.effects.runtime.invoke.assert_not_called()


def test_same_id_lost_invocation_marker_race_does_not_publish_error(worker):
    w, job = worker
    job["handoverDelivery"] = {"admissionId": ADMISSION_ID}
    w.effects.checkpoints.begin.return_value = False
    assert w.handle_sqs_batch(fenced_event(), None)["batchItemFailures"]
    w.effects.jobs.publish.assert_not_called()
    w.effects.runtime.invoke.assert_not_called()


@pytest.mark.parametrize("version", [None, True, 2, "1"])
def test_explicit_invalid_fence_never_falls_back(worker, version):
    w, _ = worker
    assert w.handle_sqs_batch(fenced_event(version=version), None)["batchItemFailures"]
    w.effects.jobs.load.assert_not_called()
    w.effects.runtime.invoke.assert_not_called()


@pytest.mark.parametrize("effect", ["bind_handover", "claim"])
def test_fenced_worker_retries_storage_failure_before_invocation(worker, effect):
    w, job = worker
    job["handoverDelivery"] = {"admissionId": ADMISSION_ID}
    getattr(w.effects.jobs, effect).side_effect = OSError("database")
    assert w.handle_sqs_batch(fenced_event(), None)["batchItemFailures"]
    w.effects.checkpoints.begin.assert_not_called()
    w.effects.runtime.invoke.assert_not_called()


@pytest.mark.parametrize(
    "status,human", [("completed", False), ("interrupted", True), ("error", False)]
)
def test_business_responses_ack_after_persistence(worker, status, human):
    w, _ = worker
    w.effects.runtime.invoke.return_value = ("answer", status, human)
    assert w.handle_sqs_batch(event(), None) == {"batchItemFailures": []}
    assert w.effects.jobs.publish.call_args.args[2] == status


def test_persistence_retry_reuses_checkpoint(worker):
    w, _ = worker
    w.effects.conversations.save_turn.side_effect = [OSError("database"), None]
    assert w.handle_sqs_batch(event(), None)["batchItemFailures"]
    assert w.handle_sqs_batch(event(), None) == {"batchItemFailures": []}
    w.effects.runtime.invoke.assert_called_once()
    assert w.effects.conversations.save_turn.call_args.kwargs["turn_id"] == "m"


@pytest.mark.parametrize("checkpoint", ["bad", {}, {"identity": "stale"}])
def test_malformed_or_stale_checkpoint_does_not_invoke(worker, checkpoint):
    w, job = worker
    w._test_checkpoints["m"] = checkpoint
    assert w.handle_sqs_batch(event(), None)["batchItemFailures"]
    w.effects.runtime.invoke.assert_not_called()


def test_checkpoint_write_failure_is_not_acknowledged(worker):
    w, _ = worker
    w.effects.checkpoints.save.side_effect = OSError("checkpoint unavailable")
    assert w.handle_sqs_batch(event(), None)["batchItemFailures"]
    w.effects.runtime.invoke.assert_called_once()
    w.effects.conversations.save_turn.assert_not_called()


@pytest.mark.parametrize("message_id", [None, "", 7])
def test_execution_rejects_missing_or_invalid_identity_before_any_effect(worker, message_id):
    w, job = worker
    with pytest.raises(ValueError, match="messageId"):
        w._execute_task(job, None, message_id)
    w.effects.jobs.claim.assert_not_called()
    w.effects.checkpoints.load.assert_not_called()
    w.effects.runtime.invoke.assert_not_called()
    w.effects.jobs.publish.assert_not_called()
    w.effects.conversations.save_turn.assert_not_called()


def test_execution_message_identity_is_required(worker):
    w, job = worker
    with pytest.raises(TypeError):
        w._execute_task(job, None)
    w.effects.runtime.invoke.assert_not_called()
    w.effects.jobs.publish.assert_not_called()


@pytest.mark.parametrize(
    "function,args",
    [
        ("update_task_status", ("j", "completed")),
        ("append_execution_log", ("j", "info", "hello")),
    ],
)
def test_status_storage_failures_propagate(monkeypatch, function, args):
    from ambient_cell.platform.job_execution import status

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
    from ambient_cell.platform.job_execution import conversation_store as store

    table = Mock()
    table.get_item.side_effect = OSError("database")
    monkeypatch.setattr(store, "conversation_table", table)
    with pytest.raises(OSError):
        getattr(store, function)(*args)


def test_short_session_ids_are_stable_and_distinct():
    from ambient_cell.domain.agent_response import build_invocation_session_id

    assert build_invocation_session_id("short") == build_invocation_session_id("short")
    assert build_invocation_session_id("short") != build_invocation_session_id("other")
    assert len(build_invocation_session_id("a" * 32)) == 33


def test_status_failure_retries_persistence_without_invocation(worker):
    w, _ = worker
    w.effects.jobs.publish.side_effect = [OSError("database"), True]
    assert w.handle_sqs_batch(event(), None)["batchItemFailures"]
    assert w.handle_sqs_batch(event(), None) == {"batchItemFailures": []}
    w.effects.runtime.invoke.assert_called_once()


def test_conversation_write_failure_propagates(monkeypatch):
    from ambient_cell.platform.job_execution import conversation_store as store

    table = Mock()
    table.get_item.return_value = {}
    monkeypatch.setattr(store, "commit_conversation", Mock(side_effect=OSError("transaction")))
    monkeypatch.setattr(store, "conversation_table", table)
    with pytest.raises(OSError):
        store.save_conversation_turn("s", "a", "human", "answer", turn_id="m")


def test_retry_after_committed_conversation_skips_append(worker):
    w, _ = worker
    w.effects.jobs.publish.side_effect = OSError("status")
    assert w.handle_sqs_batch(event(), None)["batchItemFailures"]
    w._test_checkpoints["m"]["conversationSaved"] = True
    w.effects.jobs.publish.side_effect = None
    assert not w.handle_sqs_batch(event(), None)["batchItemFailures"]
    w.effects.runtime.invoke.assert_called_once()
    w.effects.conversations.save_turn.assert_called_once()


def test_queue_record_requires_message_id(worker):
    w, _ = worker
    with pytest.raises(ValueError, match="messageId"):
        w.handle_sqs_batch({"Records": [{"body": "{}"}]}, None)
    w.effects.runtime.invoke.assert_not_called()


@pytest.mark.parametrize("conversation_saved", [True, False])
def test_late_interrupted_checkpoint_cannot_overwrite_newer_completed_turn(
    worker, conversation_saved
):
    w, job = worker
    w.effects.runtime.invoke.return_value = ("question", "interrupted", True)
    assert not w.handle_sqs_batch(event(), None)["batchItemFailures"]
    w._test_checkpoints["m"]["conversationSaved"] = conversation_saved
    newer = {
        "Records": [{"messageId": "m2", "body": json.dumps({"jobId": "j", "humanResponse": "yes"})}]
    }
    w.effects.runtime.invoke.return_value = ("finished", "completed", False)
    assert not w.handle_sqs_batch(newer, None)["batchItemFailures"]
    assert job["executionOwner"] == "m2"
    before = w.effects.jobs.publish.call_count
    assert not w.handle_sqs_batch(event(), None)["batchItemFailures"]
    assert w.effects.jobs.publish.call_count == before
    assert w.effects.jobs.publish.call_args.args == ("j", "m2", "completed", "finished")
    assert w.effects.runtime.invoke.call_count == 2


def test_new_owner_between_conversation_and_publish_is_not_overwritten(worker):
    w, job = worker

    def interleave(*args, **kwargs):
        job["executionOwner"] = "m2"

    w.effects.conversations.save_turn.side_effect = interleave
    w.effects.jobs.publish.side_effect = lambda job_id, message_id, *_: (
        job["executionOwner"] == message_id
    )
    assert not w.handle_sqs_batch(event(), None)["batchItemFailures"]
    assert job["executionOwner"] == "m2"
    assert w.effects.jobs.publish.call_count == 1


def test_changed_owner_blocks_stale_claim_before_invocation(worker):
    w, _ = worker
    w.effects.jobs.claim.side_effect = None
    w.effects.jobs.claim.return_value = False
    assert w.handle_sqs_batch(event(), None)["batchItemFailures"]
    w.effects.runtime.invoke.assert_not_called()


def test_injected_runtime_receives_continuation_context_and_stable_request(worker):
    w, _ = worker
    w.effects.conversations.context.return_value = "Assistant: Which destination?"
    batch = {
        "Records": [
            {"messageId": "m", "body": json.dumps({"jobId": "j", "humanResponse": "Paris"})}
        ]
    }
    assert not w.handle_sqs_batch(batch, None)["batchItemFailures"]
    request = w.effects.runtime.invoke.call_args.kwargs
    assert request == {
        "agent_arn": "arn",
        "session_id": "s",
        "job_id": "j",
        "prompt": "CONVERSATION CONTEXT:\nAssistant: Which destination?\n\nHUMAN RESPONSE: Paris\n\nPlease continue based on the human's response above.",
    }


def test_uncertain_runtime_result_is_not_invoked_again(worker):
    w, _ = worker
    w.effects.checkpoints.begin.side_effect = [True, False]
    w.effects.runtime.invoke.side_effect = OSError("remote outcome unknown")
    assert w.handle_sqs_batch(event(), None)["batchItemFailures"]
    assert w.handle_sqs_batch(event(), None)["batchItemFailures"]
    w.effects.runtime.invoke.assert_called_once()
    assert "reconciliation" in w.effects.jobs.publish.call_args.args[3]


def test_invocation_admission_failure_never_contacts_runtime(worker):
    w, _ = worker
    w.effects.checkpoints.begin.side_effect = OSError("marker write uncertain")
    assert w.handle_sqs_batch(event(), None)["batchItemFailures"]
    w.effects.runtime.invoke.assert_not_called()


def test_result_checkpoint_failure_blocks_reinvocation(worker):
    w, _ = worker
    w.effects.checkpoints.begin.side_effect = [True, False]
    w.effects.checkpoints.save.side_effect = OSError("result write uncertain")
    assert w.handle_sqs_batch(event(), None)["batchItemFailures"]
    assert w.handle_sqs_batch(event(), None)["batchItemFailures"]
    w.effects.runtime.invoke.assert_called_once()


def test_unknown_old_delivery_never_reclaims_a_newer_turn(worker):
    w, job = worker
    job["executionOwner"] = "newer-completed-turn"
    w.effects.checkpoints.begin.return_value = False
    assert w.handle_sqs_batch(event(), None)["batchItemFailures"]
    w.effects.jobs.claim.assert_not_called()
    w.effects.runtime.invoke.assert_not_called()
    assert job["executionOwner"] == "newer-completed-turn"
