"""Admitted writes retain their ordering and the existing queue wire contract."""

import json
from unittest.mock import Mock

import pytest


@pytest.mark.parametrize("human", [None, "Paris"])
def test_admitted_status_and_human_turn_precede_unchanged_queue_message(monkeypatch, human):
    from ambient_cell.platform.job_execution import api

    effects = Mock()
    monkeypatch.setattr(api, "_idempotency_layer", None)
    monkeypatch.setattr(api, "JOB_EXECUTION_QUEUE_URL", "test-queue")
    monkeypatch.setattr(api, "update_task_status", effects.status)
    monkeypatch.setattr(api, "append_human_turn", effects.human)
    monkeypatch.setattr(api, "sqs_client", effects.sqs)
    response = api._enqueue_once("j", human, "u", "s", "a", "request")
    assert response == {
        "status": "busy",
        "message": "Job execution queued",
        "jobId": "j",
        "sessionId": "s",
    }
    names = [call[0] for call in effects.mock_calls]
    assert names == (
        ["status", "human", "sqs.send_message"] if human else ["status", "sqs.send_message"]
    )
    effects.status.assert_called_once_with("j", "busy")
    if human:
        effects.human.assert_called_once_with("s", "a", "Paris", user_id="u")
    assert effects.sqs.send_message.call_args.kwargs["QueueUrl"] == "test-queue"
    assert json.loads(effects.sqs.send_message.call_args.kwargs["MessageBody"]) == {
        "jobId": "j",
        "humanResponse": human,
        "userId": "u",
    }
