# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""
API Gateway entry path for job execution.

Accepts `POST /jobs/{jobId}/execute`, verifies ownership, optionally
persists the human turn immediately (so the UI reflects it on the next
poll), and enqueues an SQS message for the worker to pick up. Returns
202 so API Gateway latency is bounded to the enqueue round-trip.

Idempotency: duplicate API calls for the same job + request trace land
on the same idempotency key and return the stored 202 response instead
of enqueuing twice. Scoped via the Powertools idempotency utility.
"""

from __future__ import annotations

import json
from typing import Any, Dict, Optional
from uuid import uuid4

from aws_lambda_powertools import Logger
from aws_lambda_powertools.metrics import Metrics, MetricUnit
from aws_lambda_powertools.utilities.idempotency import (
    DynamoDBPersistenceLayer,
    IdempotencyConfig,
    idempotent_function,
)

from ambient_cell.platform.conversation_limits import (
    ConversationLimitError,
    validate_message_content,
)
from ambient_cell.platform.ingress import InvalidRequestBody, decode_json_object
from ambient_cell.platform.job_execution.clients import (
    IDEMPOTENCY_TABLE,
    JOB_EXECUTION_QUEUE_URL,
    sqs_client,
    task_table,
)
from ambient_cell.platform.job_execution.conversation_store import append_human_turn
from ambient_cell.platform.job_execution.response import api_response
from ambient_cell.platform.job_execution.status import (
    claim_handover,
    fail_handover_before_send,
    record_handover_delivery,
    update_task_status,
)

logger = Logger(service="job-execution", level="INFO", child=True)
metrics = Metrics(namespace="AmbientAgents", service="job-execution")


class HandoverConflict(Exception):
    """The supplied job revision no longer awaits clarification."""


class HandoverConversationFull(Exception):
    """Conversation capacity prevented a claimed clarification from being sent."""


# Build the idempotency persistence layer lazily: if the idempotency
# table env var is unset (e.g., in local tests), fall back to a no-op
# path so the Lambda still boots. The production stack always sets it.
_idempotency_layer: Optional[DynamoDBPersistenceLayer] = None
if IDEMPOTENCY_TABLE:
    _idempotency_layer = DynamoDBPersistenceLayer(table_name=IDEMPOTENCY_TABLE)

_idempotency_config = IdempotencyConfig(
    event_key_jmespath="idempotency_key",
    # Short window: we only want to catch accidental double-clicks and
    # network-layer retries, not legitimate re-runs by the user. The
    # trace id in the key already makes distinct user actions distinct;
    # the TTL is belt-and-braces to bound the idempotency table size.
    expires_after_seconds=300,
    raise_on_no_idempotency_key=False,
    use_local_cache=True,
)


def _send_job_message(
    job_id: str, user_id: str, message_body: str, *, admission_id: Optional[str]
) -> None:
    if admission_id is not None:
        record_handover_delivery(job_id, user_id, admission_id)
    queued = sqs_client.send_message(
        QueueUrl=JOB_EXECUTION_QUEUE_URL,
        MessageBody=message_body,
    )
    if admission_id is not None:
        correlation = {"jobId": job_id, "handoverAdmissionId": admission_id}
        try:
            message_id = queued["MessageId"]
            if not isinstance(message_id, str) or not message_id:
                raise ValueError("Queue response has no message identifier")
            correlation["messageId"] = message_id
            record_handover_delivery(job_id, user_id, admission_id, message_id=message_id)
        except Exception as exc:  # pylint: disable=broad-except
            # SQS already accepted the message, so preserve the 202 and its trace cache.
            logger.warning(
                "Handover receipt acknowledgement failed",
                extra={**correlation, "error_type": type(exc).__name__},
            )


def _enqueue_once(
    job_id: str,
    human_response: Optional[str],
    user_id: str,
    session_id: Optional[str],
    agent_id: Optional[str],
    trace_id: str,
    *,
    expected_handover_revision: Optional[str] = None,
) -> Dict[str, Any]:
    """Admit enqueue effects once per cached request key.

    Powertools' idempotency decorator stores the return value keyed on
    `idempotency_key` (derived below) so a retry returns the same 202
    body without re-enqueuing. The key includes the API Gateway trace
    id so separate user actions on the same job produce separate admissions,
    while a retry of the same network request (same trace id) is
    deduped. Admission writes and SQS send are not transactional; ambiguous
    send failures can still require reconciliation before retrying effects.
    """

    def _do_enqueue() -> Dict[str, Any]:
        active_session_id, active_agent_id = session_id, agent_id
        admission_id = None
        if expected_handover_revision is None:
            update_task_status(job_id, "busy")
        else:
            admission_id = uuid4().hex
            claimed_job = claim_handover(job_id, user_id, expected_handover_revision, admission_id)
            if claimed_job is None:
                raise HandoverConflict
            active_session_id = claimed_job.get("sessionId")
            active_agent_id = claimed_job.get("agentId")
        # Persist the admitted human input before the worker consumes its message.
        if human_response and active_session_id and active_agent_id:
            try:
                append_human_turn(
                    active_session_id,
                    active_agent_id,
                    human_response,
                    user_id=user_id,
                    reserve_reply=admission_id is not None,
                )
            except ConversationLimitError as exc:
                if admission_id is None:
                    raise
                message = "Conversation is full. Copy your response, export the history, and start a new session."
                fail_handover_before_send(job_id, user_id, admission_id, message)
                raise HandoverConversationFull(message) from exc
        envelope = {"jobId": job_id, "humanResponse": human_response, "userId": user_id}
        if admission_id is not None:
            envelope["handoverAdmissionId"] = admission_id
        _send_job_message(job_id, user_id, json.dumps(envelope), admission_id=admission_id)
        metrics.add_metric(name="JobEnqueued", unit=MetricUnit.Count, value=1)
        return {
            "status": "busy",
            "message": "Job execution queued",
            "jobId": job_id,
            "sessionId": active_session_id,
        }

    if _idempotency_layer is None or not trace_id:
        # No idempotency table configured, or no trace id available
        # (local/dev invocations). Fall through without dedup.
        return _do_enqueue()

    @idempotent_function(
        data_keyword_argument="payload",
        persistence_store=_idempotency_layer,
        config=_idempotency_config,
        key_prefix="job-enqueue-v1",
    )
    def _idempotent(payload: Dict[str, Any]) -> Dict[str, Any]:
        # The decorator reads `payload["idempotency_key"]` via the
        # jmespath expression configured above.
        return _do_enqueue()

    return _idempotent(
        payload={
            "idempotency_key": f"{job_id}:{trace_id}",
        }
    )


def _validate_handover_response(body: Dict[str, Any]) -> Optional[str]:
    if "expectedHandoverRevision" not in body:
        return None
    revision = body.get("expectedHandoverRevision")
    response = body.get("humanResponse")
    if (
        not isinstance(revision, str)
        or not revision.strip()
        or not isinstance(response, str)
        or not response.strip()
    ):
        raise InvalidRequestBody("Handover revision and response text are required")
    try:
        validate_message_content(response)
    except ConversationLimitError as exc:
        raise InvalidRequestBody(str(exc)) from exc
    except UnicodeEncodeError as exc:
        raise InvalidRequestBody("Handover response must be valid UTF-8 text") from exc
    return revision


def handle_api_enqueue(event: Dict[str, Any]) -> Dict[str, Any]:
    """API Gateway handler: validate, persist human turn, enqueue."""
    try:
        path_parameters = event.get("pathParameters") or {}
        user_id = event["requestContext"]["authorizer"]["claims"]["sub"]
        body = decode_json_object(event.get("body"))
        job_id = path_parameters.get("jobId")

        if not job_id:
            return api_response(400, {"error": "Job ID required"})

        task_response = task_table.get_item(Key={"jobId": job_id})
        if "Item" not in task_response:
            return api_response(404, {"error": "Job not found"})

        job = task_response["Item"]
        if job["userId"] != user_id:
            return api_response(403, {"error": "Access denied"})

        human_response = body.get("humanResponse")
        expected_revision = _validate_handover_response(body)
        session_id = job.get("sessionId")
        agent_id = job.get("agentId")

        if not JOB_EXECUTION_QUEUE_URL:
            logger.error("JOB_EXECUTION_QUEUE_URL not configured")
            if expected_revision is None:
                update_task_status(job_id, "error", "Queue not configured")
            return api_response(500, {"error": "Queue not configured"})

        # API Gateway sets X-Amzn-Trace-Id on every request. Retries of
        # the same request (SDK retry, client retry with the same trace)
        # share the same trace id; distinct user actions get distinct
        # ones. We use this as the dedup fingerprint per job.
        headers = event.get("headers") or {}
        trace_id = headers.get("X-Amzn-Trace-Id") or headers.get("x-amzn-trace-id") or ""

        result = _enqueue_once(
            job_id,
            human_response,
            user_id,
            session_id,
            agent_id,
            trace_id,
            expected_handover_revision=expected_revision,
        )
        return api_response(202, result)
    except HandoverConversationFull as exc:
        return api_response(422, {"error": str(exc)})
    except HandoverConflict:
        return api_response(409, {"error": "Clarification is no longer pending"})
    except InvalidRequestBody as exc:
        return api_response(400, {"error": str(exc)})
    except Exception as exc:  # pylint: disable=broad-except
        logger.error("API enqueue failed", extra={"error_type": type(exc).__name__})
        return api_response(500, {"error": "API execution failed"})
