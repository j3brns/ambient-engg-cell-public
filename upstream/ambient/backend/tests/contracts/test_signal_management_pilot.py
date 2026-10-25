"""Observable HTTP and storage contracts for the signal service extraction."""

import importlib
import json
from decimal import Decimal
from unittest.mock import Mock

import pytest
from botocore.exceptions import ClientError


@pytest.fixture
def api(monkeypatch):
    import boto3

    sts = Mock()
    sts.get_caller_identity.return_value = {"Account": "123"}
    monkeypatch.setattr(boto3, "client", Mock(return_value=sts))
    module = importlib.import_module("signal_management")
    table = Mock()
    service = module.signals
    monkeypatch.setattr(service.dynamodb, "Table", Mock(return_value=table))
    monkeypatch.setattr(service, "allowed_signal_bucket", "uploads")
    notifications = Mock()
    monkeypatch.setattr(service, "notifications", notifications)
    return module, table, notifications


def request(method, path="/signals", body=None, user="u"):
    event = {
        "httpMethod": method,
        "path": path,
        "pathParameters": {"signalId": "s"},
        "requestContext": {"authorizer": {"claims": {"sub": user}}},
    }
    if body is not None:
        event["body"] = json.dumps(body)
    return event


@pytest.mark.parametrize(
    "method,path,status", [("OPTIONS", "/signals", 200), ("PATCH", "/signals", 404)]
)
def test_router_and_cors(api, method, path, status):
    module, _, _ = api
    response = module.handler(request(method, path), None)
    assert response["statusCode"] == status
    assert response["headers"]["Cache-Control"] == "no-store"
    assert response["headers"]["Access-Control-Allow-Origin"] == "http://localhost"


def test_create_normalizes_and_persists_before_notification(api):
    module, table, notifications = api
    table.get_item.return_value = {"Item": {"userId": "u"}}
    events = []
    table.put_item.side_effect = lambda **kw: events.append(("put", kw["Item"]))
    notifications.create_s3_trigger.side_effect = lambda item: events.append(("notify", item))
    result = module.handler(
        request(
            "POST",
            body={
                "signalName": "test",
                "signalType": "s3_file_upload",
                "agentId": "a",
                "configuration": {"bucketName": " uploads ", "prefix": " dir/ "},
            },
        ),
        None,
    )
    assert result["statusCode"] == 201
    item = json.loads(result["body"])
    assert item["configuration"] == {"bucketName": "uploads", "prefix": "dir/"}
    assert item["bucketName"] == "uploads" and item["autoExecute"] is False
    assert [entry[0] for entry in events] == ["put", "notify"]
    assert events[0][1] == events[1][1] == item


@pytest.mark.parametrize(
    "response,status,error",
    [({}, 404, "Agent not found"), ({"Item": {"userId": "other"}}, 403, "Access denied to agent")],
)
def test_create_agent_boundaries(api, response, status, error):
    module, table, notifications = api
    table.get_item.return_value = response
    result = module.handler(
        request(
            "POST", body={"signalName": "test", "signalType": "s3_file_upload", "agentId": "a"}
        ),
        None,
    )
    assert result["statusCode"] == status
    assert json.loads(result["body"]) == {"error": error}
    table.put_item.assert_not_called()
    notifications.create_s3_trigger.assert_not_called()


def test_list_filters_sorts_paginates_and_serializes_decimals(api):
    module, table, _ = api
    table.query.return_value = {
        "Items": [
            {"signalId": "old", "enabled": True, "createdAt": "2024", "triggerCount": Decimal("2")},
            {"signalId": "new", "enabled": True, "createdAt": "2025"},
            {"signalId": "off", "enabled": False},
        ]
    }
    event = request("GET")
    event["queryStringParameters"] = {"status": "active", "pageSize": "1", "page": "2"}
    result = module.handler(event, None)
    assert json.loads(result["body"]) == {
        "signals": [{"signalId": "old", "enabled": True, "createdAt": "2024", "triggerCount": 2}],
        "total": 2,
        "page": 2,
        "pageSize": 1,
    }
    assert table.query.call_args.kwargs["IndexName"] == "userId-signalName-index"


@pytest.mark.parametrize("method", ["GET", "PUT", "DELETE"])
@pytest.mark.parametrize("row,status", [({}, 404), ({"Item": {"userId": "other"}}, 403)])
def test_item_ownership_and_absence(api, method, row, status):
    module, table, notifications = api
    table.get_item.return_value = row
    result = module.handler(request(method, "/signals/s", body={}), None)
    assert result["statusCode"] == status
    table.update_item.assert_not_called()
    table.delete_item.assert_not_called()
    notifications.delete_s3_trigger.assert_not_called()


def test_update_and_delete_storage_contracts(api):
    module, table, notifications = api
    row = {
        "signalId": "s",
        "userId": "u",
        "enabled": True,
        "configuration": {"bucketName": "uploads"},
    }
    table.get_item.return_value = {"Item": row}
    table.update_item.return_value = {"Attributes": {**row, "enabled": False}}
    result = module.handler(
        request("PUT", "/signals/s", {"enabled": False, "autoExecute": True}), None
    )
    assert json.loads(result["body"])["enabled"] is False
    kwargs = table.update_item.call_args.kwargs
    assert kwargs["ReturnValues"] == "ALL_NEW"
    assert kwargs["ExpressionAttributeValues"][":autoExecute"] is True
    notifications.delete_s3_trigger.assert_called_once_with("s", "uploads")
    result = module.handler(request("DELETE", "/signals/s"), None)
    assert json.loads(result["body"]) == {"message": "Signal deleted successfully"}
    table.delete_item.assert_called_once_with(Key={"signalId": "s"})


def test_error_responses_preserve_existing_contract(api):
    module, table, _ = api
    malformed = request("POST")
    malformed["body"] = "{"
    assert module.handler(malformed, None)["statusCode"] == 400
    event = request("GET")
    event["requestContext"] = {}
    assert module.handler(event, None)["statusCode"] == 500
    table.query.side_effect = ClientError({"Error": {"Code": "Unavailable"}}, "Query")
    assert json.loads(module.handler(request("GET"), None)["body"])["signals"] == []


def notification_service():
    from signal_notifications import S3SignalNotifications

    dynamodb, s3, client = Mock(), Mock(), Mock()
    client.exceptions.ResourceConflictException = type("Conflict", (Exception,), {})
    client.exceptions.ResourceNotFoundException = type("Missing", (Exception,), {})
    service = S3SignalNotifications(
        dynamodb, s3, client, "signals", "processor", "us-east-1", "123"
    )
    return service, dynamodb, s3, client


def test_notification_upsert_preserves_unrelated_rules():
    service, dynamodb, s3, client = notification_service()
    s3.get_bucket_location.return_value = {}
    existing = {"Id": "external", "Events": ["s3:ObjectRemoved:*"]}
    s3.get_bucket_notification_configuration.return_value = {
        "ResponseMetadata": {},
        "LambdaFunctionConfigurations": [existing],
        "TopicConfigurations": [{"Id": "topic"}],
    }
    service.create_s3_trigger(
        {
            "signalId": "s",
            "signalType": "s3_file_upload",
            "configuration": {"bucketName": " uploads ", "prefix": "dir/"},
        }
    )
    args = s3.put_bucket_notification_configuration.call_args.kwargs
    assert args == {
        "Bucket": "uploads",
        "NotificationConfiguration": {
            "LambdaFunctionConfigurations": [
                existing,
                {
                    "Id": "signal-s",
                    "LambdaFunctionArn": "arn:aws:lambda:us-east-1:123:function:processor",
                    "Events": ["s3:ObjectCreated:*"],
                    "Filter": {"Key": {"FilterRules": [{"Name": "prefix", "Value": "dir/"}]}},
                },
            ],
            "TopicConfigurations": [{"Id": "topic"}],
        },
    }
    assert client.add_permission.call_args.kwargs["SourceAccount"] == "123"


def test_notification_orphan_pruning_and_overlap():
    service, dynamodb, s3, _ = notification_service()
    dynamodb.Table.return_value.get_item.side_effect = [{}, {"Item": {"signalId": "live"}}]
    s3.get_bucket_location.return_value = {}
    live = {"Id": "signal-live", "Events": ["s3:ObjectCreated:*"]}
    s3.get_bucket_notification_configuration.return_value = {
        "LambdaFunctionConfigurations": [{"Id": "signal-dead"}, live]
    }
    service.create_s3_trigger(
        {
            "signalId": "s",
            "signalType": "s3_file_upload",
            "configuration": {"bucketName": "uploads"},
        }
    )
    assert s3.put_bucket_notification_configuration.call_args.kwargs[
        "NotificationConfiguration"
    ] == {"LambdaFunctionConfigurations": [live]}


def test_notification_delete_preserves_unrelated_configuration():
    service, _, s3, client = notification_service()
    s3.get_bucket_notification_configuration.return_value = {
        "LambdaFunctionConfigurations": [{"Id": "signal-s"}, {"Id": "external"}],
        "QueueConfigurations": [{"Id": "queue"}],
    }
    service.delete_s3_trigger("s", " uploads ")
    assert s3.put_bucket_notification_configuration.call_args.kwargs == {
        "Bucket": "uploads",
        "NotificationConfiguration": {
            "LambdaFunctionConfigurations": [{"Id": "external"}],
            "QueueConfigurations": [{"Id": "queue"}],
        },
    }
    client.remove_permission.assert_called_once_with(
        FunctionName="processor", StatementId="s3-invoke-signal-s"
    )
