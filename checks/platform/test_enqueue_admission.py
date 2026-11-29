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
    effects.sqs.send_message.return_value = {"MessageId": "message-17"}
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

    from ambient_cell.platform.job_execution.status import observe_handover_delivery

    api, event, effects = clarification_request

    def observe_before_ack(**kwargs):
        envelope = json.loads(kwargs["MessageBody"])
        observe_handover_delivery("j", envelope["handoverAdmissionId"], "message-17")
        return {"MessageId": "message-17"}

    effects.sqs.send_message.side_effect = observe_before_ack
    accepted = api.handle_api_enqueue(event)
    assert accepted["statusCode"] == 202
    assert json.loads(accepted["body"])["sessionId"] == "s"
    assert [call[0] for call in effects.mock_calls] == [
        "table.get_item",
        "table.update_item",
        "human",
        "table.update_item",
        "sqs.send_message",
        "table.update_item",
        "table.update_item",
    ]
    update, sending, observed, acknowledged = [
        call.kwargs for call in effects.table.update_item.call_args_list
    ]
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
    assert "handoverDelivery = :receipt" in update["UpdateExpression"]
    claimed = update["ExpressionAttributeValues"][":receipt"]
    admission_id = claimed["admissionId"]
    assert len(admission_id) == 32
    assert json.loads(effects.sqs.send_message.call_args.kwargs["MessageBody"]) == {
        "jobId": "j",
        "humanResponse": "Paris",
        "userId": "u",
        "handoverAdmissionId": admission_id,
    }
    assert claimed == {
        "revision": "revision",
        "admissionId": admission_id,
        "phase": "claimed",
        "recordedAt": update["ExpressionAttributeValues"][":now"],
    }
    assert observed["UpdateExpression"] == (
        "SET handoverDelivery.observedMessageId = :messageId, handoverDelivery.observedAt = :now"
    )
    assert observed["ConditionExpression"] == (
        Attr("handoverDelivery.admissionId").eq(admission_id)
        & Attr("handoverDelivery.phase").is_in(["sending", "acknowledged"])
        & Attr("handoverDelivery.observedMessageId").not_exists()
    )
    assert observed["ExpressionAttributeValues"][":messageId"] == "message-17"
    for receipt_update, prior_phase, phase in (
        (sending, "claimed", "sending"),
        (acknowledged, "sending", "acknowledged"),
    ):
        expected_update = "SET handoverDelivery.#phase = :phase, handoverDelivery.recordedAt = :now"
        assert receipt_update["ConditionExpression"] == (
            Attr("userId").eq("u")
            & Attr("handoverDelivery.admissionId").eq(admission_id)
            & Attr("handoverDelivery.phase").eq(prior_phase)
        )
        receipt = receipt_update["ExpressionAttributeValues"].copy()
        assert receipt.pop(":now")
        expected = {":phase": phase}
        if phase == "acknowledged":
            expected[":messageId"] = "message-17"
            expected_update += ", handoverDelivery.messageId = :messageId"
        assert receipt_update["UpdateExpression"] == expected_update
        assert receipt == expected

    effects.table.update_item.side_effect = ConditionalConflict
    response = api.handle_api_enqueue(event)
    assert response["statusCode"] == 409
    assert json.loads(response["body"]) == {"error": "Clarification is no longer pending"}
    effects.human.assert_called_once_with("s", "a", "Paris", user_id="u")
    effects.sqs.send_message.assert_called_once()


def test_full_clarification_conversation_records_recovery_without_sending(
    clarification_request, monkeypatch
):
    from boto3.dynamodb.conditions import Attr
    from botocore.exceptions import ClientError

    from ambient_cell.platform.conversation_limits import MAX_MESSAGES
    from ambient_cell.platform.job_execution import conversation_store

    api, event, effects = clarification_request
    monkeypatch.setattr(api, "append_human_turn", conversation_store.append_human_turn)
    conversation = Mock()
    conversation.get_item.return_value = {
        "Item": {"messages": [{"type": "human", "content": "Earlier"}] * MAX_MESSAGES}
    }
    conversation.update_item.side_effect = ClientError(
        {"Error": {"Code": "ConditionalCheckFailedException"}}, "UpdateItem"
    )
    monkeypatch.setattr(conversation_store, "conversation_table", conversation)

    response = api.handle_api_enqueue(event)

    assert response["statusCode"] == 422
    message = json.loads(response["body"])["error"]
    assert "start a new session" in message
    effects.sqs.send_message.assert_not_called()
    conversation.update_item.assert_called_once()
    assert (
        conversation.update_item.call_args.kwargs["ExpressionAttributeValues"][
            ":remaining_messages"
        ]
        == MAX_MESSAGES - 1
    )
    claim, failure = [call.kwargs for call in effects.table.update_item.call_args_list]
    receipt = claim["ExpressionAttributeValues"][":receipt"]
    assert receipt["phase"] == "claimed"
    assert failure["ConditionExpression"] == (
        Attr("userId").eq("u")
        & Attr("status").eq("busy")
        & Attr("handoverDelivery.admissionId").eq(receipt["admissionId"])
        & Attr("handoverDelivery.phase").eq("claimed")
    )
    assert failure["ExpressionAttributeValues"][":error"] == "error"
    assert failure["ExpressionAttributeValues"][":message"] == message


@pytest.mark.parametrize(
    "failure,expected_status,update_count,send_count",
    [("human", 500, 1, 0), ("sending", 500, 2, 0), ("sqs", 500, 2, 1), ("ack", 202, 3, 1)],
)
def test_clarification_delivery_failure_leaves_conservative_evidence(
    clarification_request, monkeypatch, failure, expected_status, update_count, send_count
):
    api, event, effects = clarification_request
    logger = Mock()
    monkeypatch.setattr(api, "logger", logger)
    claim = effects.table.update_item.return_value
    if failure == "human":
        effects.human.side_effect = TimeoutError
    elif failure == "sending":
        effects.table.update_item.side_effect = [claim, TimeoutError]
    elif failure == "sqs":
        effects.sqs.send_message.side_effect = TimeoutError
    else:
        effects.table.update_item.side_effect = [claim, {}, ConditionalConflict]

    result = api.handle_api_enqueue(event)
    assert result["statusCode"] == expected_status
    assert effects.table.update_item.call_count == update_count
    assert effects.sqs.send_message.call_count == send_count
    if failure == "sqs":
        receipt = effects.table.update_item.call_args.kwargs["ExpressionAttributeValues"]
        assert receipt[":phase"] == "sending"
        assert ":messageId" not in receipt
    if failure == "ack":
        logger.warning.assert_called_once_with(
            "Handover receipt acknowledgement failed",
            extra={
                "jobId": "j",
                "handoverAdmissionId": json.loads(
                    effects.sqs.send_message.call_args.kwargs["MessageBody"]
                )["handoverAdmissionId"],
                "messageId": "message-17",
                "error_type": "ConditionalConflict",
            },
        )


def test_worker_observation_ignores_an_obsolete_or_missing_receipt(clarification_request):
    from ambient_cell.platform.job_execution.status import observe_handover_delivery

    _, _, effects = clarification_request
    effects.table.update_item.side_effect = ConditionalConflict
    observe_handover_delivery("j", "a" * 32, "message-17")
    effects.table.update_item.assert_called_once()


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
        claims = [
            call
            for call in effects.table.update_item.call_args_list
            if call.kwargs.get("ReturnValues") == "ALL_OLD"
        ]
        assert len(claims) == 1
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
    assert effects.table.update_item.call_count == 3
    effects.sqs.send_message.assert_called_once()
