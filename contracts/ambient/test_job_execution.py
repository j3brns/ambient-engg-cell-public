import json
from pathlib import Path

import pytest
from botocore.exceptions import ClientError


def seed(p):
    job = dict(
        jobId="job",
        agentId="agent",
        sessionId="session-123456789012345678901234567890",
        userId="owner",
        prompt="Plan a trip",
        status="ready",
    )
    p["tables"]["TASK_REGISTRY_TABLE"].put_item(Item=job)
    p["tables"]["AGENT_REGISTRY_TABLE"].put_item(
        Item={
            "agentId": "agent",
            "agentArn": "arn:aws:bedrock-agentcore:us-east-1:000000000000:runtime/test",
            "agentName": "Test",
        }
    )
    return job


def event(human=None, trace="same-request"):
    return {
        "pathParameters": {"jobId": "job"},
        "body": json.dumps({"humanResponse": human}),
        "headers": {"X-Amzn-Trace-Id": trace},
        "requestContext": {"authorizer": {"claims": {"sub": "owner"}}},
    }


def receive(p):
    return (
        p["sqs"]
        .receive_message(QueueUrl=p["queue"], MaxNumberOfMessages=10, WaitTimeSeconds=0)
        .get("Messages", [])
    )


def item(p, role, key):
    return p["tables"][role].get_item(Key=key, ConsistentRead=True)["Item"]


def test_real_powertools_persistence_deduplicates_after_cache_clear(platform):
    p = platform
    seed(p)
    first = p["api"].handle_api_enqueue(event())
    assert first["statusCode"] == 202
    # Prove DynamoDB, rather than the in-process cache, handles the retry.
    p["api"]._idempotency_config.use_local_cache = False
    p["api"]._idempotency_layer.use_local_cache = False
    duplicate = p["api"].handle_api_enqueue(event())
    assert duplicate["statusCode"] == first["statusCode"]
    assert json.loads(duplicate["body"]) == json.loads(first["body"])
    messages = receive(p)
    assert len(messages) == 1
    assert json.loads(messages[0]["Body"]) == {
        "jobId": "job",
        "humanResponse": None,
        "userId": "owner",
    }
    records = p["tables"]["IDEMPOTENCY_TABLE"].scan(ConsistentRead=True)["Items"]
    assert len(records) == 1
    assert records[0]["status"] == "COMPLETED"
    assert records[0]["id"].startswith("job-enqueue-v1#")
    assert "expiration" in records[0]
    assert p["api"].handle_api_enqueue(event(trace="distinct-request"))["statusCode"] == 202
    assert len(receive(p)) == 1


def test_conditional_create_preserves_existing_and_atomic_append(platform):
    p = platform
    s = p["store"]
    s._ensure_conversation_exists("s", "agent", "owner")
    table = p["tables"]["CONVERSATION_STORE_TABLE"]
    with pytest.raises(ClientError) as error:
        table.put_item(
            Item={"sessionId": "s"}, ConditionExpression="attribute_not_exists(sessionId)"
        )
    assert error.value.response["Error"]["Code"] == "ConditionalCheckFailedException"
    s._ensure_conversation_exists("s", "other", "intruder")
    s.append_human_turn("s", "agent", "hello", "owner")
    s.save_conversation_turn("s", "agent", "hello", "reply", "owner")
    conversation = item(p, "CONVERSATION_STORE_TABLE", {"sessionId": "s"})
    assert conversation["agentId"] == "agent"
    assert conversation["userId"] == "owner"
    assert [(m["type"], m["content"]) for m in conversation["messages"]] == [
        ("human", "hello"),
        ("ai", "reply"),
    ]
    assert s.load_conversation_context("s", "other") == ""


def test_sqs_to_interruption_to_conversation_continuation(platform, monkeypatch):
    p = platform
    job = seed(p)
    surface = json.loads(
        (Path(__file__).parents[1] / "fixtures/jobs-clarification.json").read_text()
    )
    p["replies"].extend(
        [
            {"status": "interrupted", "question": "Which city?", "clarificationSurface": surface},
            {"status": "completed", "result": {"text": "Paris trip"}},
        ]
    )
    revision = None
    for human in [None, "Paris"]:
        request = event(human, str(human))
        if human:
            request["body"] = json.dumps(
                {"humanResponse": human, "expectedHandoverRevision": revision}
            )
            stale = {
                **request,
                "body": json.dumps({"humanResponse": human, "expectedHandoverRevision": "stale"}),
            }
            assert p["api"].handle_api_enqueue(stale)["statusCode"] == 409
        assert p["api"].handle_api_enqueue(request)["statusCode"] == 202
        messages = receive(p)
        assert len(messages) == 1
        result = p["worker"].handle_sqs_batch(
            {"Records": [{"messageId": m["MessageId"], "body": m["Body"]} for m in messages]}, None
        )
        assert result == {"batchItemFailures": []}
        for m in messages:
            p["sqs"].delete_message(QueueUrl=p["queue"], ReceiptHandle=m["ReceiptHandle"])
        stored = item(p, "TASK_REGISTRY_TABLE", {"jobId": "job"})
        assert stored["status"] == ("interrupted" if human is None else "completed")
        assert stored["requiresAction"] == (human is None)
        if human is None:
            revision = stored["updatedAt"]
            assert json.loads(stored["clarificationSurface"]) == surface
            monkeypatch.setenv("REGION", "us-east-1")
            from ambient_cell.platform import job_management

            monkeypatch.setattr(job_management, "task_table", p["tables"]["TASK_REGISTRY_TABLE"])
            assert job_management.get_task("other", "job")["statusCode"] == 403
            detail = job_management.get_task("owner", "job")
            assert detail["statusCode"] == 200
            response = json.loads(detail["body"])
            assert json.loads(response["clarificationSurface"]) == surface
            output = Path("dist/verification/a2ui-job-capture.json")
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(
                json.dumps(
                    {
                        "updatedAt": response["updatedAt"],
                        "clarificationSurface": response["clarificationSurface"],
                    }
                )
            )
    assert "clarificationSurface" not in stored
    assert stored["finalResult"] == "Paris trip"
    prompt = json.loads(p["calls"][1]["payload"])["prompt"]
    assert "Human: Plan a trip" in prompt and "Assistant: Which city?" in prompt
    assert "HUMAN RESPONSE: Paris" in prompt
    conversation = item(p, "CONVERSATION_STORE_TABLE", {"sessionId": job["sessionId"]})
    assert [m["content"] for m in conversation["messages"]] == [
        "Plan a trip",
        "Which city?",
        "Paris",
        "Paris trip",
    ]


@pytest.mark.parametrize("open_slots", [0, 1])
def test_conversation_without_reply_space_stops_clarification_before_send(platform, open_slots):
    from ambient_cell.platform.conversation_limits import MAX_MESSAGES

    p = platform
    job = seed(p)
    p["tables"]["TASK_REGISTRY_TABLE"].put_item(
        Item={**job, "status": "interrupted", "requiresAction": True, "updatedAt": "revision"}
    )
    earlier = "Paris" if open_slots == 0 else "Earlier"
    messages = [{"type": "human", "content": earlier}] * (MAX_MESSAGES - open_slots)
    p["tables"]["CONVERSATION_STORE_TABLE"].put_item(
        Item={"sessionId": job["sessionId"], "messages": messages}
    )
    request = event("Paris")
    request["body"] = json.dumps({"humanResponse": "Paris", "expectedHandoverRevision": "revision"})

    failure = p["api"].handle_api_enqueue(request)

    assert failure["statusCode"] == 422
    stored = item(p, "TASK_REGISTRY_TABLE", {"jobId": "job"})
    assert stored["status"] == "error"
    assert stored["errorMessage"] == json.loads(failure["body"])["error"]
    assert stored["requiresAction"] is False
    assert set(stored["handoverDelivery"]) == {"revision", "admissionId", "phase", "recordedAt"}
    assert stored["handoverDelivery"]["phase"] == "claimed"
    assert p["api"].handle_api_enqueue(request)["statusCode"] == 409
    assert (
        item(p, "CONVERSATION_STORE_TABLE", {"sessionId": job["sessionId"]})["messages"] == messages
    )
    assert receive(p) == []


def test_clarification_with_two_slots_saves_equal_text_and_worker_reply(platform, monkeypatch):
    from ambient_cell.platform.conversation_limits import MAX_MESSAGES

    monkeypatch.setenv("REGION", "us-east-1")
    from ambient_cell.platform import conversation_management

    monkeypatch.setattr(
        conversation_management,
        "conversation_table",
        platform["tables"]["CONVERSATION_STORE_TABLE"],
    )

    p = platform
    job = seed(p)
    p["tables"]["TASK_REGISTRY_TABLE"].put_item(
        Item={**job, "status": "interrupted", "requiresAction": True, "updatedAt": "revision"}
    )
    messages = [{"type": "human", "content": "Paris"}] * (MAX_MESSAGES - 2)
    p["tables"]["CONVERSATION_STORE_TABLE"].put_item(
        Item={
            "sessionId": job["sessionId"],
            "agentId": job["agentId"],
            "userId": job["userId"],
            "messages": messages,
        }
    )
    request = event("Paris")
    request["body"] = json.dumps({"humanResponse": "Paris", "expectedHandoverRevision": "revision"})
    p["replies"].append({"status": "completed", "result": {"text": "Paris trip"}})

    assert p["api"].handle_api_enqueue(request)["statusCode"] == 202
    direct_append = {
        **event(),
        "httpMethod": "POST",
        "pathParameters": {"sessionId": job["sessionId"]},
        "body": json.dumps({"type": "human", "content": "Competing turn"}),
    }
    rejection = conversation_management.handler(direct_append, None)
    assert rejection["statusCode"] == 409
    assert "Conversation is full" in json.loads(rejection["body"])["error"]
    queued = receive(p)
    assert len(queued) == 1
    message = queued[0]
    assert p["worker"].handle_sqs_batch(
        {"Records": [{"messageId": message["MessageId"], "body": message["Body"]}]}, None
    ) == {"batchItemFailures": []}
    history = item(p, "CONVERSATION_STORE_TABLE", {"sessionId": job["sessionId"]})["messages"]
    assert history[:-2] == messages
    assert [(turn["type"], turn["content"]) for turn in history[-2:]] == [
        ("human", "Paris"),
        ("ai", "Paris trip"),
    ]


def test_late_queue_ack_preserves_worker_observation_and_newer_receipt(platform):
    from ambient_cell.platform.job_execution.status import (
        claim_handover,
        observe_handover_delivery,
        record_handover_delivery,
    )

    p = platform
    job = seed(p)
    key = {"jobId": job["jobId"]}
    revision = "first-revision"
    first_admission = "a" * 32
    next_admission = "b" * 32
    p["tables"]["TASK_REGISTRY_TABLE"].put_item(
        Item={**job, "status": "interrupted", "requiresAction": True, "updatedAt": revision}
    )
    assert claim_handover("job", "owner", revision, first_admission) is not None
    record_handover_delivery("job", "owner", first_admission)
    sent = p["sqs"].send_message(
        QueueUrl=p["queue"],
        MessageBody=json.dumps(
            {"jobId": "job", "userId": "owner", "handoverAdmissionId": first_admission}
        ),
    )
    (message,) = receive(p)
    message_id = message["MessageId"]
    assert message_id == sent["MessageId"]
    p["replies"].append({"status": "interrupted", "question": "Which city?"})
    assert p["worker"].handle_sqs_batch(
        {"Records": [{"messageId": message_id, "body": message["Body"]}]}, None
    ) == {"batchItemFailures": []}
    observed_job = item(p, "TASK_REGISTRY_TABLE", key)
    observed = observed_job["handoverDelivery"]
    assert observed["phase"] == "sending"
    assert observed["observedMessageId"] == message_id
    assert "messageId" not in observed

    record_handover_delivery("job", "owner", first_admission, message_id=message_id)
    acknowledged_job = item(p, "TASK_REGISTRY_TABLE", key)
    acknowledged = acknowledged_job["handoverDelivery"]
    assert acknowledged["phase"] == "acknowledged"
    assert acknowledged["messageId"] == acknowledged["observedMessageId"] == message_id
    assert acknowledged["observedAt"] == observed["observedAt"]
    assert acknowledged_job["executionOwner"] == observed_job["executionOwner"] == message_id
    assert acknowledged_job["status"] == "interrupted"

    assert claim_handover("job", "owner", acknowledged_job["updatedAt"], next_admission)
    record_handover_delivery("job", "owner", next_admission)
    newer = item(p, "TASK_REGISTRY_TABLE", key)["handoverDelivery"]
    assert newer["admissionId"] == next_admission
    observe_handover_delivery("job", first_admission, message_id)
    with pytest.raises(ClientError) as error:
        record_handover_delivery("job", "owner", first_admission, message_id=message_id)
    assert error.value.response["Error"]["Code"] == "ConditionalCheckFailedException"
    assert item(p, "TASK_REGISTRY_TABLE", key)["handoverDelivery"] == newer


def test_marked_admission_executes_only_one_physical_queue_message(platform):
    from ambient_cell.platform.job_execution.status import claim_handover, record_handover_delivery

    p = platform
    job = seed(p)
    key = {"jobId": job["jobId"]}
    admission = "a" * 32
    revision = "pending-revision"
    p["tables"]["TASK_REGISTRY_TABLE"].put_item(
        Item={**job, "status": "interrupted", "requiresAction": True, "updatedAt": revision}
    )
    assert claim_handover("job", "owner", revision, admission) is not None
    record_handover_delivery("job", "owner", admission)
    body = json.dumps(
        {
            "jobId": "job",
            "userId": "owner",
            "humanResponse": "Paris",
            "handoverAdmissionId": admission,
            "handoverFenceVersion": 1,
        }
    )
    records = []
    for _ in range(2):
        sent = p["sqs"].send_message(QueueUrl=p["queue"], MessageBody=body)
        (message,) = receive(p)
        assert message["MessageId"] == sent["MessageId"]
        records.append({"messageId": message["MessageId"], "body": message["Body"]})
    assert records[0]["messageId"] != records[1]["messageId"]

    p["replies"].extend(
        [
            {"status": "completed", "result": "Paris trip"},
            {"status": "completed", "result": "Duplicate trip"},
        ]
    )
    for record in [records[0], records[1], records[0]]:
        assert p["worker"].handle_sqs_batch({"Records": [record]}, None) == {
            "batchItemFailures": []
        }

    assert len(p["calls"]) == 1
    completed = item(p, "TASK_REGISTRY_TABLE", key)
    assert completed["status"] == "completed"
    assert completed["executionOwner"] == records[0]["messageId"]
    assert completed["handoverDelivery"]["executionMessageId"] == records[0]["messageId"]


@pytest.mark.parametrize("conversation_saved", [False, True], ids=["append", "publish"])
def test_stale_marked_result_cannot_write_over_newer_admission(
    platform, monkeypatch, conversation_saved
):
    from ambient_cell.platform.job_execution.status import claim_handover, record_handover_delivery

    p = platform
    job = seed(p)
    key = {"jobId": job["jobId"]}
    task_table = p["tables"]["TASK_REGISTRY_TABLE"]
    admission = "a" * 32
    task_table.put_item(
        Item={**job, "status": "interrupted", "requiresAction": True, "updatedAt": "pending"}
    )
    assert claim_handover("job", "owner", "pending", admission) is not None
    record_handover_delivery("job", "owner", admission)
    p["store"].append_human_turn(job["sessionId"], "agent", "Paris", "owner")
    p["sqs"].send_message(
        QueueUrl=p["queue"],
        MessageBody=json.dumps(
            {
                "jobId": "job",
                "userId": "owner",
                "humanResponse": "Paris",
                "handoverAdmissionId": admission,
                "handoverFenceVersion": 1,
            }
        ),
    )
    (message,) = receive(p)
    message_id = message["MessageId"]
    batch = {"Records": [{"messageId": message_id, "body": message["Body"]}]}
    worker = p["worker"]
    p["replies"].append({"status": "interrupted", "question": "Which dates?"})
    if conversation_saved:
        assert worker.handle_sqs_batch(batch, None) == {"batchItemFailures": []}
        effects, operation = worker.effects.jobs, "publish"
    else:
        effects, operation = worker.effects.conversations, "save_turn"
        with monkeypatch.context() as patch:

            def fail_save(*args, **kwargs):
                raise RuntimeError("scripted outage after checkpoint save")

            patch.setattr(effects, operation, fail_save)
            assert worker.handle_sqs_batch(batch, None)["batchItemFailures"]
        # Model an interruption opened independently while the saved turn awaits persistence.
        task_table.update_item(
            Key=key,
            UpdateExpression="SET #status = :interrupted, requiresAction = :yes",
            ExpressionAttributeNames={"#status": "status"},
            ExpressionAttributeValues={":interrupted": "interrupted", ":yes": True},
        )

    checkpoint = worker.effects.checkpoints.load(message_id)
    assert checkpoint["conversationSaved"] is conversation_saved
    revision = item(p, "TASK_REGISTRY_TABLE", key)["updatedAt"]
    original = getattr(effects, operation)
    newer = {}
    conversation_key = {"sessionId": job["sessionId"]}

    def replace_admission_before_old_write(*args, **kwargs):
        assert claim_handover("job", "owner", revision, "b" * 32) is not None
        p["store"].append_human_turn(job["sessionId"], "agent", "Next dates", "owner")
        newer["job"] = item(p, "TASK_REGISTRY_TABLE", key)
        newer["conversation"] = item(p, "CONVERSATION_STORE_TABLE", conversation_key)
        return original(*args, **kwargs)

    monkeypatch.setattr(effects, operation, replace_admission_before_old_write)
    result = worker.handle_sqs_batch(batch, None)
    assert newer["job"]["status"] == "busy"
    assert item(p, "CONVERSATION_STORE_TABLE", conversation_key) == newer["conversation"]
    assert item(p, "TASK_REGISTRY_TABLE", key) == newer["job"]
    assert worker.effects.checkpoints.load(message_id) == checkpoint
    retry = [{"itemIdentifier": message_id}] if not conversation_saved else []
    assert result == {"batchItemFailures": retry}
    assert worker.handle_sqs_batch(batch, None) == {"batchItemFailures": []}
    assert len(p["calls"]) == 1


def test_partial_batch_reports_parse_and_shape_failures(platform):
    p = platform
    seed(p)
    p["replies"].append({"status": "completed", "result": "ok"})
    records = [
        {"messageId": "parse", "body": "{"},
        {"messageId": "shape", "body": "[]"},
        {"messageId": "good", "body": json.dumps({"jobId": "job"})},
    ]
    assert p["worker"].handle_sqs_batch({"Records": records}, None) == {
        "batchItemFailures": [{"itemIdentifier": "parse"}, {"itemIdentifier": "shape"}]
    }
    assert item(p, "TASK_REGISTRY_TABLE", {"jobId": "job"})["status"] == "completed"


def test_agentcore_transport_failure_is_retried(platform):
    p = platform
    seed(p)
    p["replies"].append(RuntimeError("scripted AgentCore transport outage"))
    assert p["worker"].handle_sqs_batch(
        {"Records": [{"messageId": "retry-me", "body": '{"jobId":"job"}'}]}, None
    ) == {"batchItemFailures": [{"itemIdentifier": "retry-me"}]}


def test_known_result_recovery_reuses_checkpoint(platform, monkeypatch):
    p = platform
    job = seed(p)
    p["replies"].append({"status": "completed", "result": "persisted answer"})
    original = p["worker"].effects.jobs.publish
    failures = []

    def fail_once(job_id, message_id, status, *args):
        if status == "completed" and not failures:
            failures.append(status)
            raise RuntimeError("scripted status-store outage after conversation commit")
        return original(job_id, message_id, status, *args)

    monkeypatch.setattr(p["worker"].effects.jobs, "publish", fail_once)
    record = {"messageId": "recover-known-result", "body": json.dumps({"jobId": "job"})}
    batch = {"Records": [record]}
    assert p["worker"].handle_sqs_batch(batch, None) == {
        "batchItemFailures": [{"itemIdentifier": "recover-known-result"}]
    }
    assert p["worker"].handle_sqs_batch(batch, None) == {"batchItemFailures": []}
    assert len(p["calls"]) == 1
    assert item(p, "TASK_REGISTRY_TABLE", {"jobId": "job"})["status"] == "completed"
    messages = item(p, "CONVERSATION_STORE_TABLE", {"sessionId": job["sessionId"]})["messages"]
    assert [message["content"] for message in messages] == ["Plan a trip", "persisted answer"]
    checkpoint = p["tables"]["IDEMPOTENCY_TABLE"].scan(ConsistentRead=True)["Items"]
    assert len(checkpoint) == 2
    checkpoint = [item for item in checkpoint if item["id"].startswith("job-result#")]
    assert len(checkpoint) == 1 and checkpoint[0]["conversationSaved"] is True
    assert checkpoint[0]["id"].startswith("job-result#")
    assert "expiration" in checkpoint[0]


def test_old_interrupted_delivery_cannot_overwrite_newer_completion(platform):
    p = platform
    job = seed(p)
    p["replies"].extend(
        [
            {"status": "interrupted", "question": "Which city?"},
            {"status": "completed", "result": "Paris trip"},
        ]
    )
    first = {"messageId": "old-turn", "body": json.dumps({"jobId": "job"})}
    newer = {
        "messageId": "new-turn",
        "body": json.dumps({"jobId": "job", "humanResponse": "Paris"}),
    }
    for record in [first, newer]:
        assert p["worker"].handle_sqs_batch({"Records": [record]}, None) == {
            "batchItemFailures": []
        }
    before = item(p, "TASK_REGISTRY_TABLE", {"jobId": "job"})
    conversation = item(p, "CONVERSATION_STORE_TABLE", {"sessionId": job["sessionId"]})
    assert p["worker"].handle_sqs_batch({"Records": [first]}, None) == {"batchItemFailures": []}
    assert item(p, "TASK_REGISTRY_TABLE", {"jobId": "job"}) == before
    assert before["status"] == "completed" and before["requiresAction"] is False
    assert item(p, "CONVERSATION_STORE_TABLE", {"sessionId": job["sessionId"]}) == conversation
    assert len(p["calls"]) == 2


@pytest.mark.parametrize("later_human", [None, "Rome"])
def test_cached_api_retry_preserves_completed_job_and_conversation(platform, later_human):
    p = platform
    job = seed(p)
    p["replies"].extend(
        [
            {"status": "interrupted", "question": "Which city?"},
            {"status": "completed", "result": "Paris trip"},
        ]
    )
    turns = [(None, "initial"), ("Paris", "human-Paris")]
    if later_human:
        turns.append((later_human, "later-request"))
        p["replies"].append({"status": "completed", "result": "Rome trip"})
    continuation_reply = None
    for human, trace in turns:
        response = p["api"].handle_api_enqueue(event(human, trace))
        assert response["statusCode"] == 202
        if trace == "human-Paris":
            continuation_reply = response
        messages = receive(p)
        assert len(messages) == 1
        assert p["worker"].handle_sqs_batch(
            {
                "Records": [
                    {"messageId": message["MessageId"], "body": message["Body"]}
                    for message in messages
                ]
            },
            None,
        ) == {"batchItemFailures": []}
        for message in messages:
            p["sqs"].delete_message(QueueUrl=p["queue"], ReceiptHandle=message["ReceiptHandle"])
    before = item(p, "TASK_REGISTRY_TABLE", {"jobId": "job"})
    conversation = item(p, "CONVERSATION_STORE_TABLE", {"sessionId": job["sessionId"]})
    calls = len(p["calls"])
    assert before["status"] == "completed" and before["requiresAction"] is False
    # Prove cached DynamoDB admission, not just process-local caching, gates all writes.
    p["api"]._idempotency_config.use_local_cache = False
    p["api"]._idempotency_layer.use_local_cache = False
    retry = p["api"].handle_api_enqueue(event("Paris", "human-Paris"))
    assert retry["statusCode"] == 202
    assert json.loads(retry["body"]) == json.loads(continuation_reply["body"])
    assert item(p, "TASK_REGISTRY_TABLE", {"jobId": "job"}) == before
    assert item(p, "CONVERSATION_STORE_TABLE", {"sessionId": job["sessionId"]}) == conversation
    assert receive(p) == []
    assert len(p["calls"]) == calls == len(turns)
    forbidden = event("Paris", "human-Paris")
    forbidden["requestContext"]["authorizer"]["claims"]["sub"] = "other"
    assert p["api"].handle_api_enqueue(forbidden)["statusCode"] == 403
    assert item(p, "TASK_REGISTRY_TABLE", {"jobId": "job"}) == before


def test_uncertain_invocation_is_not_repeated_after_queue_retry(platform, monkeypatch):
    p = platform
    seed(p)
    p["replies"].append(OSError("remote outcome is unknown"))
    batch = {"Records": [{"messageId": "uncertain-turn", "body": json.dumps({"jobId": "job"})}]}
    assert p["worker"].handle_sqs_batch(batch, None)["batchItemFailures"]
    assert p["worker"].handle_sqs_batch(batch, None)["batchItemFailures"]
    assert len(p["calls"]) == 1
    assert item(p, "TASK_REGISTRY_TABLE", {"jobId": "job"})["status"] == "error"


def test_conversation_growth_condition_rejects_overflow_atomically(platform):
    from botocore.exceptions import ClientError

    from ambient_cell.platform.conversation_limits import bounded_append

    p = platform
    table = p["tables"]["CONVERSATION_STORE_TABLE"]
    table.put_item(Item={"sessionId": "capacity", "messages": [{"content": "x"}] * 16})
    with pytest.raises(ClientError) as error:
        table.update_item(
            **bounded_append(
                {
                    "Key": {"sessionId": "capacity"},
                    "UpdateExpression": "SET messages = list_append(messages, :turn)",
                    "ExpressionAttributeValues": {":turn": [{"content": "seventeenth"}]},
                }
            )
        )
    assert error.value.response["Error"]["Code"] == "ConditionalCheckFailedException"
    assert (
        len(table.get_item(Key={"sessionId": "capacity"}, ConsistentRead=True)["Item"]["messages"])
        == 16
    )
