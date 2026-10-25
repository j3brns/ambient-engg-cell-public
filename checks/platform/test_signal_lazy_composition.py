"""Cold imports and explicit account-identity effect boundaries; no live AWS."""

import os
import subprocess
import sys
from unittest.mock import Mock

import pytest
from botocore.exceptions import ClientError

from ambient_cell.platform.signal_api_service import SignalService
from ambient_cell.platform.signal_management import SignalAPI
from ambient_cell.platform.signal_notifications import S3SignalNotifications


def notifications(provider):
    dynamodb, s3, client = Mock(), Mock(), Mock()
    client.exceptions.ResourceConflictException = type("Conflict", (Exception,), {})
    client.exceptions.ResourceNotFoundException = type("Missing", (Exception,), {})
    return (
        S3SignalNotifications(
            dynamodb,
            s3,
            client,
            "signals",
            "processor",
            "us-east-1",
            provider,
        ),
        dynamodb,
        s3,
        client,
    )


def signal():
    return {
        "signalId": "s",
        "signalType": "s3_file_upload",
        "configuration": {"bucketName": "uploads"},
    }


def test_all_platform_modules_import_without_sdk_requests():
    env = dict(os.environ)
    env.update(
        AWS_ACCESS_KEY_ID="test",
        AWS_SECRET_ACCESS_KEY="test",
        AWS_DEFAULT_REGION="us-east-1",
        AWS_EC2_METADATA_DISABLED="true",
        AWS_CONFIG_FILE="/dev/null",
        AWS_SHARED_CREDENTIALS_FILE="/dev/null",
        AWS_ENDPOINT_URL="http://127.0.0.1:1",
        REGION="us-east-1",
        TASK_REGISTRY_TABLE="tasks",
        CONVERSATION_STORE_TABLE="conversations",
        AGENT_REGISTRY_TABLE="agents",
        CHAT_THREADS_TABLE="threads",
        CHAT_EXECUTION_FUNCTION_NAME="chat",
        AMBIENT_SIGNALS_TABLE="signals",
        IDEMPOTENCY_TABLE="idempotency",
        ALLOWED_ORIGIN="http://localhost",
    )
    script = """
import importlib
import pkgutil
import boto3
import ambient_cell.platform
attempts = []
def deny(request, **kwargs):
    attempts.append(request.url)
    raise AssertionError('SDK HTTP attempted during cold import')
boto3.setup_default_session()
boto3.DEFAULT_SESSION.events.register('before-send', deny)
for module in pkgutil.walk_packages(ambient_cell.platform.__path__, ambient_cell.platform.__name__ + '.'):
    importlib.import_module(module.name)
assert not attempts, attempts
"""
    subprocess.run([sys.executable, "-c", script], check=True, env=env)


@pytest.mark.parametrize("method", ["OPTIONS", "PATCH"])
def test_unrouted_requests_never_construct_service(method):
    factory = Mock(side_effect=AssertionError("unnecessary AWS composition"))
    response = SignalAPI(factory).handler({"httpMethod": method, "path": "/signals"}, None)
    assert response["statusCode"] == (200 if method == "OPTIONS" else 404)
    factory.assert_not_called()


@pytest.mark.parametrize("case", ["not-s3", "no-bucket", "no-processor"])
def test_identity_is_only_resolved_for_eligible_permission_work(case):
    provider = Mock(side_effect=AssertionError("unnecessary STS lookup"))
    service, _, _, client = notifications(provider)
    item = signal()
    if case == "not-s3":
        item["signalType"] = "schedule"
    elif case == "no-bucket":
        item["configuration"] = {}
    else:
        service.processor_function_name = None
    if case == "not-s3":
        service.create_s3_trigger(item)
    else:
        with pytest.raises((ValueError, RuntimeError)):
            service.create_s3_trigger(item)
    provider.assert_not_called()
    client.add_permission.assert_not_called()


def test_account_identity_failure_propagates_before_permission_or_notification_write():
    failure = ClientError(
        {"Error": {"Code": "AccessDenied", "Message": "denied"}}, "GetCallerIdentity"
    )
    provider = Mock(side_effect=failure)
    service, _, s3, client = notifications(provider)
    with pytest.raises(ClientError) as raised:
        service.create_s3_trigger(signal())
    assert raised.value is failure
    provider.assert_called_once_with()
    client.add_permission.assert_not_called()
    s3.put_bucket_notification_configuration.assert_not_called()


def test_same_resolved_account_authorizes_permission_and_notification_arn():
    provider = Mock(return_value="123456789012")
    service, _, s3, client = notifications(provider)
    s3.get_bucket_location.return_value = {}
    s3.get_bucket_notification_configuration.return_value = {}
    service.create_s3_trigger(signal())
    provider.assert_called_once_with()
    assert client.add_permission.call_args.kwargs["SourceAccount"] == "123456789012"
    configuration = s3.put_bucket_notification_configuration.call_args.kwargs[
        "NotificationConfiguration"
    ]
    assert (
        configuration["LambdaFunctionConfigurations"][0]["LambdaFunctionArn"]
        == "arn:aws:lambda:us-east-1:123456789012:function:processor"
    )


def test_request_authorization_happens_before_account_identity_effect():
    provider = Mock(side_effect=AssertionError("unauthorized STS lookup"))
    effects, dynamodb, _, client = notifications(provider)
    dynamodb.Table.return_value.get_item.return_value = {"Item": {"userId": "someone-else"}}
    service = SignalService(dynamodb, "signals", "agents", "uploads", effects)
    import json

    response = service.create_signal(
        {
            "body": json.dumps(
                {
                    "signalName": "s",
                    "agentId": "a",
                    "signalType": "s3_file_upload",
                    "configuration": {"bucketName": "uploads"},
                }
            ),
            "requestContext": {"authorizer": {"claims": {"sub": "u"}}},
        }
    )
    assert response["statusCode"] == 403
    provider.assert_not_called()
    client.add_permission.assert_not_called()


def test_account_identity_failure_reaches_existing_http_error_boundary():
    failure = ClientError({"Error": {"Code": "AccessDenied"}}, "GetCallerIdentity")
    provider = Mock(side_effect=failure)
    effects, dynamodb, _, client = notifications(provider)
    dynamodb.Table.return_value.get_item.return_value = {"Item": {"userId": "u"}}
    service = SignalService(dynamodb, "signals", "agents", "uploads", effects)
    import json

    response = SignalAPI(lambda: service).handler(
        {
            "httpMethod": "POST",
            "path": "/signals",
            "body": json.dumps(
                {
                    "signalName": "s",
                    "agentId": "a",
                    "signalType": "s3_file_upload",
                    "configuration": {"bucketName": "uploads"},
                }
            ),
            "requestContext": {"authorizer": {"claims": {"sub": "u"}}},
        },
        None,
    )
    assert response["statusCode"] == 503
    provider.assert_called_once_with()
    client.add_permission.assert_not_called()
