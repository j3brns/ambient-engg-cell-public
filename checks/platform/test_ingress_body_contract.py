"""Authenticated ingress rejects client body errors before SDK effects."""

import importlib
import json
from unittest.mock import Mock

import pytest

ROUTES = [
    ("agent_management", "POST", "/agents", {}, "register_agent"),
    ("agent_management", "PUT", "/agents/a", {"agentId": "a"}, "update_agent"),
    ("chat_management", "POST", "/chats", {}, "_create_thread"),
    ("chat_management", "POST", "/chats/{threadId}/messages", {"threadId": "t"}, "_send_message"),
    (
        "conversation_management",
        "POST",
        "/conversations/{sessionId}/messages",
        {"sessionId": "s"},
        "add_conversation_message",
    ),
    ("job_management", "POST", "/jobs", {}, "create_task"),
    ("job_management", "PUT", "/jobs/j", {"jobId": "j"}, "update_task"),
    ("job_execution.api", "POST", "/jobs/j/execute", {"jobId": "j"}, None),
]


@pytest.fixture(params=ROUTES, ids=[f"{row[0]}-{row[1]}-{row[2]}" for row in ROUTES])
def ingress(request, monkeypatch):
    module_name, method, path, parameters, operation = request.param
    monkeypatch.setenv("CHAT_THREADS_TABLE", "threads")
    monkeypatch.setenv("CHAT_EXECUTION_FUNCTION_NAME", "chat-executor")
    module = importlib.import_module("ambient_cell.platform." + module_name)
    sdk = Mock()
    for name in (
        "dynamodb",
        "agent_table",
        "task_table",
        "threads_table",
        "conversation_table",
        "lambda_client",
        "sqs_client",
        "bedrock_agent_runtime",
        "bedrock_agentcore",
    ):
        if hasattr(module, name):
            monkeypatch.setattr(module, name, sdk)
    if module_name == "job_execution.api":
        monkeypatch.setattr(module, "append_human_turn", sdk.append_human_turn)
        monkeypatch.setattr(module, "update_task_status", sdk.update_task_status)
        monkeypatch.setattr(module, "_enqueue_once", sdk.enqueue)
    event = {
        "httpMethod": method,
        "path": path,
        "resource": path,
        "pathParameters": parameters,
        "requestContext": {"authorizer": {"claims": {"sub": "u"}}},
    }
    handler = (
        module.handle_api_enqueue
        if module_name == "job_execution.api"
        else lambda event: module.handler(event, None)
    )
    return module, handler, event, sdk, operation


@pytest.mark.parametrize("body", ["{", "[]", "null", '"text"', "12", "true"])
def test_malformed_or_nonobject_body_returns_400_before_sdk_effects(ingress, body):
    _, handler, event, sdk, _ = ingress
    event["body"] = body
    response = handler(event)
    assert response["statusCode"] == 400
    assert json.loads(response["body"]) == {"error": "Request body must be a JSON object"}
    assert sdk.mock_calls == []


def test_identity_is_extracted_before_body_validation(ingress, monkeypatch):
    module, handler, event, sdk, _ = ingress
    event["requestContext"] = {}
    event["body"] = "{"
    decoder = Mock(side_effect=AssertionError("body parsed before identity"))
    monkeypatch.setattr(module, "decode_json_object", decoder)
    assert handler(event)["statusCode"] == 500
    decoder.assert_not_called()
    assert sdk.mock_calls == []


@pytest.mark.parametrize("body", [None, ""])
def test_empty_body_retains_empty_object_dispatch(ingress, monkeypatch, body):
    module, handler, event, sdk, operation = ingress
    event["body"] = body
    if operation:
        dispatch = Mock(return_value={"statusCode": 200, "body": "{}"})
        monkeypatch.setattr(module, operation, dispatch)
        assert handler(event)["statusCode"] == 200
        assert dispatch.call_args.args[-1] == {}
        assert sdk.mock_calls == []
    else:
        sdk.get_item.return_value = {"Item": {"userId": "u", "sessionId": "s", "agentId": "a"}}
        sdk.enqueue.return_value = {"jobId": "j", "status": "queued"}
        monkeypatch.setattr(module, "JOB_EXECUTION_QUEUE_URL", "test-queue")
        assert handler(event)["statusCode"] == 202
        assert sdk.enqueue.call_args.args[:4] == ("j", None, "u", "s")
