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


class ConditionalConflict(Exception):
    pass


@pytest.fixture
def clarification_request(monkeypatch):
    from ambient_cell.platform.job_execution import api, status

    effects = Mock()
    effects.table.get_item.return_value = {
        "Item": {"userId": "u", "sessionId": "old-session", "agentId": "old-agent"}
    }
    effects.table.update_item.return_value = {"Attributes": {"sessionId": "s", "agentId": "a"}}
    effects.table.meta.client.exceptions.ConditionalCheckFailedException = ConditionalConflict
    monkeypatch.setattr(api, "task_table", effects.table)
    monkeypatch.setattr(status, "task_table", effects.table)
    monkeypatch.setattr(api, "append_human_turn", effects.human)
    monkeypatch.setattr(api, "sqs_client", effects.sqs)
    monkeypatch.setattr(api, "_idempotency_layer", None)
    monkeypatch.setattr(api, "JOB_EXECUTION_QUEUE_URL", "test-queue")
    event = {
        "pathParameters": {"jobId": "j"},
        "requestContext": {"authorizer": {"claims": {"sub": "u"}}},
        "body": json.dumps({"humanResponse": "Paris", "expectedHandoverRevision": "revision"}),
    }
    return api, event, effects


def test_clarification_admission_claims_exact_revision_before_side_effects(clarification_request):
    from boto3.dynamodb.conditions import Attr

    api, event, effects = clarification_request
    accepted = api.handle_api_enqueue(event)
    assert accepted["statusCode"] == 202
    assert json.loads(accepted["body"])["sessionId"] == "s"
    assert [call[0] for call in effects.mock_calls] == [
        "table.get_item",
        "table.update_item",
        "human",
        "sqs.send_message",
    ]
    update = effects.table.update_item.call_args.kwargs
    assert update["Key"] == {"jobId": "j"}
    assert update["ReturnValues"] == "ALL_OLD"
    assert update["ConditionExpression"] == (
        Attr("userId").eq("u")
        & Attr("status").eq("interrupted")
        & Attr("requiresAction").eq(True)
        & Attr("updatedAt").eq("revision")
    )
    assert update["ExpressionAttributeValues"][":cleared"] is False
    assert update["ExpressionAttributeValues"][":busy"] == "busy"

    effects.table.update_item.side_effect = ConditionalConflict
    response = api.handle_api_enqueue(event)
    assert response["statusCode"] == 409
    assert json.loads(response["body"]) == {"error": "Clarification is no longer pending"}
    effects.human.assert_called_once_with("s", "a", "Paris", user_id="u")
    effects.sqs.send_message.assert_called_once()


@pytest.mark.parametrize(
    "revision,response", [(None, "Paris"), (" ", "Paris"), ("r", " "), ("r", [])]
)
def test_clarification_requires_revision_and_text(clarification_request, revision, response):
    api, event, effects = clarification_request
    event["body"] = json.dumps({"humanResponse": response, "expectedHandoverRevision": revision})
    assert api.handle_api_enqueue(event)["statusCode"] == 400
    effects.table.update_item.assert_not_called()
    effects.human.assert_not_called()
    effects.sqs.send_message.assert_not_called()


@pytest.mark.parametrize(
    "suffix,status_code,error",
    [("", 202, None), ("a", 400, "UTF-8 bytes"), ("\ud800", 400, "valid UTF-8 text")],
    ids=["max-bytes", "over-limit", "invalid-unicode"],
)
def test_clarification_checks_utf8_limit_before_claim(
    clarification_request, suffix, status_code, error
):
    from ambient_cell.platform.conversation_limits import MAX_MESSAGE_BYTES

    api, event, effects = clarification_request
    text = "\N{LATIN SMALL LETTER E WITH ACUTE}" * (MAX_MESSAGE_BYTES // 2) + suffix
    event["body"] = json.dumps({"humanResponse": text, "expectedHandoverRevision": "revision"})
    response = api.handle_api_enqueue(event)
    assert response["statusCode"] == status_code
    if error is None:
        effects.table.update_item.assert_called_once()
        effects.human.assert_called_once_with("s", "a", text, user_id="u")
        effects.sqs.send_message.assert_called_once()
    else:
        assert error in json.loads(response["body"])["error"]
        effects.table.update_item.assert_not_called()
        effects.human.assert_not_called()
        effects.sqs.send_message.assert_not_called()


def test_cached_clarification_replay_skips_the_revision_claim(clarification_request, monkeypatch):
    api, event, effects = clarification_request
    saved = {}

    def cached_by_trace(**_kwargs):
        def wrap(function):
            def cached(*, payload):
                key = payload["idempotency_key"]
                if key not in saved:
                    saved[key] = function(payload)
                return saved[key]

            return cached

        return wrap

    monkeypatch.setattr(api, "_idempotency_layer", object())
    monkeypatch.setattr(api, "idempotent_function", cached_by_trace)
    event["headers"] = {"X-Amzn-Trace-Id": "request"}
    first = api.handle_api_enqueue(event)
    assert first["statusCode"] == 202
    effects.table.update_item.side_effect = ConditionalConflict
    assert api.handle_api_enqueue(event) == first
    effects.table.update_item.assert_called_once()
    effects.sqs.send_message.assert_called_once()
