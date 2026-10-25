"""Additional platform contracts; all persistence uses the loopback emulator.

S3 notifications and Lambda dispatch are explicitly delivered by the test, not
claimed to be emulator-managed event integrations. Only AgentCore is scripted.
"""

import importlib
import io
import json
import sys
import time
import uuid

import boto3
import pytest
from botocore.config import Config


def decode(response, status=200):
    assert response["statusCode"] == status, response
    return json.loads(response["body"])


def until(read, predicate):
    deadline = time.monotonic() + 5
    while True:
        value = read()
        if predicate(value):
            return value
        if time.monotonic() >= deadline:
            pytest.fail(f"Emulator index did not converge: {value}")
        time.sleep(0.05)


@pytest.fixture
def surfaces(platform, local_only, monkeypatch):
    p = {**platform, "tables": dict(platform["tables"])}
    ddb = boto3.resource("dynamodb", endpoint_url=local_only)
    extra = []

    def table(role, key, indexes=()):
        definitions = {key}
        gsis = []
        for name, partition, sort in indexes:
            definitions.update([partition, sort])
            gsis.append(
                {
                    "IndexName": name,
                    "KeySchema": [
                        {"AttributeName": partition, "KeyType": "HASH"},
                        {"AttributeName": sort, "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                }
            )
        kwargs = dict(
            TableName="surface-" + uuid.uuid4().hex,
            KeySchema=[{"AttributeName": key, "KeyType": "HASH"}],
            AttributeDefinitions=[
                {"AttributeName": n, "AttributeType": "S"} for n in sorted(definitions)
            ],
            BillingMode="PAY_PER_REQUEST",
        )
        if gsis:
            kwargs["GlobalSecondaryIndexes"] = gsis
        result = ddb.create_table(**kwargs)
        result.wait_until_exists()
        extra.append(result)
        monkeypatch.setenv(role, result.name)
        p["tables"][role] = result
        return result

    table("TASK_REGISTRY_TABLE", "jobId", [("jobType-nextRun-index", "jobType", "nextRun")])
    table("AGENT_REGISTRY_TABLE", "agentId", [("userId-agentName-index", "userId", "agentName")])
    table(
        "AMBIENT_SIGNALS_TABLE",
        "signalId",
        [("bucketName-signalId-index", "bucketName", "signalId")],
    )
    table("CHAT_THREADS_TABLE", "threadId", [("userId-updatedAt-index", "userId", "updatedAt")])
    monkeypatch.setenv("REGION", "us-east-1")
    monkeypatch.setenv("CHAT_EXECUTION_FUNCTION_NAME", "explicit-test-dispatch")
    for name in [
        "agent_management",
        "scheduler",
        "signal_processor",
        "chat_management",
        "chat_execution",
    ]:
        qualified = "ambient_cell.platform." + name
        sys.modules.pop(qualified, None)
        p[name] = importlib.import_module(qualified)
    yield p
    for t in extra:
        t.delete()


def agent(p):
    registered = decode(
        p["agent_management"].register_agent(
            "owner",
            {
                "agentName": "Contract Agent",
                "agentType": "user_initiated",
                "agentArn": "arn:aws:bedrock-agentcore:us-east-1:000000000000:runtime/test",
            },
        ),
        201,
    )
    return registered


def test_registry_crud_and_owner_boundary(surfaces):
    p = surfaces
    a = agent(p)
    m = p["agent_management"]
    assert decode(m.get_agent("owner", a["agentId"]))["agentName"] == "Contract Agent"
    assert m.get_agent("intruder", a["agentId"])["statusCode"] == 403
    assert m.update_agent("intruder", a["agentId"], {"agentName": "stolen"})["statusCode"] == 403
    decode(m.update_agent("owner", a["agentId"], {"agentName": "Renamed"}))
    assert decode(m.get_agent("owner", a["agentId"]))["agentName"] == "Renamed"
    listed = until(lambda: decode(m.list_agents("owner", {})), lambda result: result["total"] == 1)
    assert listed["agents"][0]["agentId"] == a["agentId"]
    assert m.delete_agent("intruder", a["agentId"])["statusCode"] == 403
    decode(m.delete_agent("owner", a["agentId"]))
    assert m.get_agent("owner", a["agentId"])["statusCode"] == 404


def test_scheduler_handler_gsi_due_only_and_queue_contract(surfaces):
    p = surfaces
    task = p["tables"]["TASK_REGISTRY_TABLE"]
    for job_id, status, enabled, next_run in [
        ("due", "idle", True, "2000-01-01T00:00:00"),
        ("busy", "busy", True, "2000-01-01T00:00:00"),
        ("disabled", "idle", False, "2000-01-01T00:00:00"),
        ("future", "idle", True, "2999-01-01T00:00:00"),
    ]:
        task.put_item(
            Item={
                "jobId": job_id,
                "jobType": "scheduled",
                "status": status,
                "nextRun": next_run,
                "schedule": {"enabled": enabled, "type": "one_time"},
            }
        )
    scheduler = p["scheduler"]
    until(
        lambda: scheduler.find_due_tasks("2026-10-25T00:00:00"),
        lambda found: [j["jobId"] for j in found] == ["due"],
    )
    response = decode(scheduler.handler({}, None))
    assert response["processedTasks"] == 1
    messages = (
        p["sqs"].receive_message(QueueUrl=p["queue"], MaxNumberOfMessages=10).get("Messages", [])
    )
    assert len(messages) == 1
    payload = json.loads(messages[0]["Body"])
    assert (
        payload["jobId"] == "due"
        and payload["scheduledExecution"] is True
        and payload["scheduledAt"]
    )
    assert (
        task.get_item(Key={"jobId": "due"}, ConsistentRead=True)["Item"]["status"]
        == "scheduled_for_execution"
    )
    assert decode(scheduler.handler({}, None))["processedTasks"] == 0


def test_s3_fixture_notification_signal_dedup_and_cooldown(surfaces, local_only):
    p = surfaces
    a = agent(p)
    s3 = boto3.client("s3", endpoint_url=local_only, config=Config(s3={"addressing_style": "path"}))
    bucket = "contract-" + uuid.uuid4().hex
    key = "uploads/fixture.txt"
    s3.create_bucket(Bucket=bucket)
    try:
        uploaded = s3.put_object(Bucket=bucket, Key=key, Body=b"synthetic fixture only\n")
        assert s3.get_object(Bucket=bucket, Key=key)["Body"].read() == b"synthetic fixture only\n"
        signals = p["tables"]["AMBIENT_SIGNALS_TABLE"]
        signals.put_item(
            Item={
                "signalId": "signal",
                "signalName": "Text upload",
                "signalType": "s3_file_upload",
                "userId": "owner",
                "agentId": a["agentId"],
                "bucketName": bucket,
                "enabled": True,
                "autoExecute": True,
                "configuration": {"bucketName": bucket, "prefix": "uploads/", "suffix": ".txt"},
            }
        )
        until(
            lambda: signals.query(
                IndexName="bucketName-signalId-index",
                KeyConditionExpression="bucketName = :b",
                ExpressionAttributeValues={":b": bucket},
            )["Items"],
            bool,
        )
        notification = {
            "Records": [
                {
                    "eventSource": "aws:s3",
                    "eventName": "ObjectCreated:Put",
                    "eventTime": "2026-10-25T00:00:00Z",
                    "s3": {
                        "bucket": {"name": bucket},
                        "object": {"key": key, "eTag": uploaded["ETag"].strip('"'), "size": 23},
                    },
                }
            ]
        }
        processor = p["signal_processor"]
        first = decode(processor.process_s3_signal(notification))["results"][0]
        assert first["autoExecute"] is True
        processor._idempotency_config.use_local_cache = False
        processor._idempotency_layer.use_local_cache = False
        assert decode(processor.process_s3_signal(notification))["results"][0] == first
        assert p["tables"]["TASK_REGISTRY_TABLE"].scan(ConsistentRead=True)["Count"] == 1
        assert p["tables"]["IDEMPOTENCY_TABLE"].scan(ConsistentRead=True)["Count"] == 1
        notification["Records"][0]["eventTime"] = "2026-10-25T00:00:01Z"
        second = decode(processor.process_s3_signal(notification))["results"][0]
        assert second["jobId"] != first["jobId"] and second["autoExecute"] is False
        tasks = p["tables"]["TASK_REGISTRY_TABLE"].scan(ConsistentRead=True)["Items"]
        assert {t["status"] for t in tasks} == {"busy", "idle"}
        assert all("<untrusted_signal_metadata>" in t["prompt"] for t in tasks)
        messages = (
            p["sqs"]
            .receive_message(QueueUrl=p["queue"], MaxNumberOfMessages=10)
            .get("Messages", [])
        )
        assert len(messages) == 1
        assert json.loads(messages[0]["Body"]) == {
            "jobId": first["jobId"],
            "signalTriggered": True,
            "signalId": "signal",
        }
    finally:
        s3.delete_object(Bucket=bucket, Key=key)
        s3.delete_bucket(Bucket=bucket)


def test_standalone_chat_thread_and_scripted_executor_continuation(surfaces, monkeypatch):
    p = surfaces
    a = agent(p)
    management = p["chat_management"]
    assert management._create_thread("intruder", {"agentId": a["agentId"]})["statusCode"] == 403
    thread = decode(
        management._create_thread("owner", {"agentId": a["agentId"], "title": "Fixture chat"}), 201
    )
    assert management._get_thread("intruder", thread["threadId"])["statusCode"] == 404
    executor = p["chat_execution"]
    replies = [
        {"status": "interrupted", "question": "Which city?"},
        {"status": "completed", "result": "Paris itinerary"},
    ]
    calls = []

    class ScriptedAgentCore:
        def invoke_agent_runtime(self, **kwargs):
            calls.append(kwargs)
            return {"response": io.BytesIO(json.dumps(replies.pop(0)).encode())}

    monkeypatch.setattr(executor, "_agentcore_client_for_arn", lambda arn: ScriptedAgentCore())
    # The async Lambda event is delivered explicitly; no Lambda control-plane
    # invoke or automatic event execution is claimed by this contract.
    for message, continuation, expected in [
        ("Plan a trip", False, "awaiting_human"),
        ("Paris", True, "idle"),
    ]:
        management._append_conversation_turn(
            thread["sessionId"], a["agentId"], "owner", "human", message
        )
        result = executor.handler(
            {
                "threadId": thread["threadId"],
                "sessionId": thread["sessionId"],
                "agentId": a["agentId"],
                "userId": "owner",
                "message": message,
                "isHumanResponse": continuation,
            },
            None,
        )
        assert result["statusCode"] == 200
        assert decode(management._get_thread("owner", thread["threadId"]))["status"] == expected
    assert "Which city?" in json.loads(calls[1]["payload"])["prompt"]
    conversation = p["tables"]["CONVERSATION_STORE_TABLE"].get_item(
        Key={"sessionId": thread["sessionId"]}, ConsistentRead=True
    )["Item"]
    assert [m["content"] for m in conversation["messages"]] == [
        "Plan a trip",
        "Which city?",
        "Paris",
        "Paris itinerary",
    ]
    decode(management._delete_thread("owner", thread["threadId"]))
    assert "Item" not in p["tables"]["CONVERSATION_STORE_TABLE"].get_item(
        Key={"sessionId": thread["sessionId"]}
    )


def test_scheduler_stale_selection_cannot_enqueue_twice(surfaces):
    p = surfaces
    job = {
        "jobId": "raced",
        "jobType": "scheduled",
        "status": "idle",
        "nextRun": "2000-01-01T00:00:00",
        "schedule": {"enabled": True, "type": "one_time"},
    }
    p["tables"]["TASK_REGISTRY_TABLE"].put_item(Item=job)
    # Deterministic interleaving: two invocations already selected the same
    # snapshot before either made its purported duplicate-prevention update.
    p["scheduler"].process_due_task(dict(job), "2026-10-25T00:00:00")
    p["scheduler"].process_due_task(dict(job), "2026-10-25T00:00:00")
    messages = (
        p["sqs"].receive_message(QueueUrl=p["queue"], MaxNumberOfMessages=10).get("Messages", [])
    )
    assert len(messages) == 1


def test_signal_provisioning_failure_can_be_reconciled_by_id(surfaces, local_only):
    from ambient_cell.platform.signal_api_service import SignalService

    p = surfaces
    registered = agent(p)
    signal_table = p["tables"]["AMBIENT_SIGNALS_TABLE"]

    class Notifications:
        fail = True

        def create_s3_trigger(self, signal):
            if self.fail:
                raise OSError("notification acknowledgement unavailable")

    notifications = Notifications()
    service = SignalService(
        boto3.resource("dynamodb", endpoint_url=local_only),
        signal_table.name,
        p["tables"]["AGENT_REGISTRY_TABLE"].name,
        "uploads",
        notifications,
    )
    event = {
        "body": json.dumps(
            {
                "signalName": "reconcile",
                "signalType": "s3_file_upload",
                "agentId": registered["agentId"],
                "configuration": {"bucketName": "uploads"},
            }
        ),
        "requestContext": {"authorizer": {"claims": {"sub": "owner"}}},
    }
    result = decode(service.create_signal(event), 503)
    signal_id = result["signalId"]
    saved = signal_table.get_item(Key={"signalId": signal_id}, ConsistentRead=True)["Item"]
    assert saved["enabled"] is False and saved["provisioningState"] == "pending"
    notifications.fail = False
    event.update(body=json.dumps({"enabled": True}), pathParameters={"signalId": signal_id})
    decode(service.update_signal(event))
    saved = signal_table.get_item(Key={"signalId": signal_id}, ConsistentRead=True)["Item"]
    assert saved["enabled"] is True and saved["provisioningState"] == "active"


@pytest.mark.parametrize(
    "operation",
    [
        "configuration_only",
        "deleted_during_creation",
        "deleted_during_update",
        "revised_during_creation",
    ],
)
def test_signal_activation_preserves_state_and_never_resurrects_deleted_records(
    surfaces, local_only, operation
):
    from ambient_cell.platform.signal_api_service import SignalService

    p = surfaces
    registered = agent(p)
    table = p["tables"]["AMBIENT_SIGNALS_TABLE"]

    class Notifications:
        delete_during_notification = False

        def create_s3_trigger(self, signal):
            if self.delete_during_notification:
                table.delete_item(Key={"signalId": signal["signalId"]})
            if operation == "revised_during_creation":
                table.update_item(
                    Key={"signalId": signal["signalId"]},
                    UpdateExpression="SET provisioningRevision = :new",
                    ExpressionAttributeValues={":new": "a-newer-provisioning-attempt"},
                )

    notifications = Notifications()
    service = SignalService(
        boto3.resource("dynamodb", endpoint_url=local_only),
        table.name,
        p["tables"]["AGENT_REGISTRY_TABLE"].name,
        "uploads",
        notifications,
    )
    event = {
        "body": json.dumps(
            {
                "signalName": "test",
                "signalType": "s3_file_upload",
                "agentId": registered["agentId"],
                "configuration": {"bucketName": "uploads"},
            }
        ),
        "requestContext": {"authorizer": {"claims": {"sub": "owner"}}},
    }
    notifications.delete_during_notification = operation == "deleted_during_creation"
    response = service.create_signal(event)
    if operation == "revised_during_creation":
        result = decode(response, 503)
        current = table.get_item(Key={"signalId": result["signalId"]}, ConsistentRead=True)["Item"]
        assert current["enabled"] is False
        assert current["provisioningRevision"] == "a-newer-provisioning-attempt"
        return
    if operation == "deleted_during_creation":
        result = decode(response, 503)
        assert "Item" not in table.get_item(
            Key={"signalId": result["signalId"]}, ConsistentRead=True
        )
        return
    saved = decode(response, 201)
    signal_id = saved["signalId"]
    notifications.delete_during_notification = operation == "deleted_during_update"
    event.update(
        body=json.dumps({"configuration": {"bucketName": "uploads", "prefix": "new/"}}),
        pathParameters={"signalId": signal_id},
    )
    response = service.update_signal(event)
    actual = table.get_item(Key={"signalId": signal_id}, ConsistentRead=True)
    if operation == "deleted_during_update":
        assert response["statusCode"] != 200
        assert "Item" not in actual
    else:
        assert decode(response)["enabled"] is True
        assert actual["Item"]["enabled"] is True
        assert actual["Item"]["configuration"]["prefix"] == "new/"
