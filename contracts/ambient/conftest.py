"""Local emulator only. Real SDK/Powertools; only AgentCore is scripted."""

import importlib
import io
import json
import os
import sys
import uuid
from pathlib import Path
from urllib.parse import urlparse

import boto3
import pytest
from botocore.httpsession import URLLib3Session


@pytest.fixture(scope="session", autouse=True)
def local_only():
    endpoint = os.environ.get("FLOCI_ENDPOINT", "http://127.0.0.1:4566")
    parsed = urlparse(endpoint)
    if (
        parsed.scheme != "http"
        or parsed.hostname not in {"localhost", "127.0.0.1", "::1", "floci"}
        or parsed.username
        or parsed.password
    ):
        pytest.fail("FLOCI_ENDPOINT must be HTTP loopback or the isolated CI floci service alias")
    env = dict(os.environ)
    for key in list(os.environ):
        if key.startswith("AWS_"):
            del os.environ[key]
    os.environ.update(
        AWS_ACCESS_KEY_ID="test",
        AWS_SECRET_ACCESS_KEY="test",
        AWS_DEFAULT_REGION="us-east-1",
        AWS_EC2_METADATA_DISABLED="true",
        AWS_ENDPOINT_URL=endpoint,
        AWS_CONFIG_FILE="/dev/null",
        AWS_SHARED_CREDENTIALS_FILE="/dev/null",
        ALLOWED_ORIGIN="http://localhost",
    )
    original = URLLib3Session.send

    def send(session, request):
        url = urlparse(request.url)
        if (url.scheme, url.hostname, url.port) != (parsed.scheme, parsed.hostname, parsed.port):
            raise AssertionError(f"Non-emulator SDK request blocked: {url.scheme}://{url.netloc}")
        return original(session, request)

    URLLib3Session.send = send
    boto3.DEFAULT_SESSION = None
    yield endpoint
    URLLib3Session.send = original
    os.environ.clear()
    os.environ.update(env)
    boto3.DEFAULT_SESSION = None


@pytest.fixture
def platform(local_only, monkeypatch):
    suffix = uuid.uuid4().hex[:12]
    ddb = boto3.resource("dynamodb", endpoint_url=local_only)
    sqs = boto3.client("sqs", endpoint_url=local_only)
    tables = {}
    for role, key in [
        ("TASK_REGISTRY_TABLE", "jobId"),
        ("AGENT_REGISTRY_TABLE", "agentId"),
        ("CONVERSATION_STORE_TABLE", "sessionId"),
        ("IDEMPOTENCY_TABLE", "id"),
    ]:
        name = f"contract-{role.lower()}-{suffix}"
        table = ddb.create_table(
            TableName=name,
            KeySchema=[{"AttributeName": key, "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": key, "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
        table.wait_until_exists()
        tables[role] = table
        monkeypatch.setenv(role, name)
    queue = sqs.create_queue(QueueName=f"contract-{suffix}")["QueueUrl"]
    monkeypatch.setenv("JOB_EXECUTION_QUEUE_URL", queue)
    sys.path.insert(
        0,
        str(Path(__file__).resolve().parents[2] / "upstream/ambient/backend/functions/multi_agent"),
    )
    for name in list(sys.modules):
        if name == "job_execution" or name.startswith("job_execution."):
            del sys.modules[name]
    api = importlib.import_module("job_execution.api")
    worker = importlib.import_module("job_execution.worker")
    store = importlib.import_module("job_execution.conversation_store")
    agent_client = importlib.import_module("job_execution.agent_client")
    calls, replies = [], []

    class ScriptedAgentCore:
        def invoke_agent_runtime(self, **kwargs):
            calls.append(kwargs)
            reply = replies.pop(0)
            if isinstance(reply, Exception):
                raise reply
            return {"response": io.BytesIO(json.dumps(reply).encode())}

    # Explicit test-only injection at unsupported external service factory.
    monkeypatch.setattr(agent_client, "agentcore_client_for_arn", lambda arn: ScriptedAgentCore())
    state = dict(
        api=api,
        worker=worker,
        store=store,
        tables=tables,
        sqs=sqs,
        queue=queue,
        calls=calls,
        replies=replies,
    )
    yield state
    sqs.delete_queue(QueueUrl=queue)
    for table in tables.values():
        table.delete()
