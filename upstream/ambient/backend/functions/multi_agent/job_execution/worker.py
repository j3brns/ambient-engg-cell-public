# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""
SQS worker entry path for job execution.

Consumes `job-execution-queue` messages one at a time (batch_size=1 on
the event source, with `report_batch_item_failures` enabled), invokes
AgentCore Runtime for the referenced job, persists the agent's reply
to the conversation store, and updates the job status.

Any raised exception bubbles up to the handler so the message is
retried up to the queue's maxReceiveCount, after which SQS moves it to
the DLQ.
"""

from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime
from typing import Any, Dict, List, Optional

from aws_lambda_powertools import Logger
from aws_lambda_powertools.metrics import Metrics, MetricUnit

from . import checkpoint_store
from .agent_client import invoke_agent, parse_agent_response
from .clients import agent_table, task_table
from .conversation_store import (
    load_conversation_context,
    save_conversation_turn,
)
from .status import (
    append_execution_log,
    claim_execution,
    publish_execution,
    update_task_field,
    update_task_status,
)

logger = Logger(service="job-execution", level="INFO", child=True)
metrics = Metrics(namespace="AmbientAgents", service="job-execution")


def handle_sqs_batch(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """Process an SQS batch and report partial failures.

    Returning a `batchItemFailures` array tells SQS which individual
    records failed; the rest are acked. Any record that fails moves
    toward the DLQ on its next failed receive.
    """
    failures: List[Dict[str, str]] = []
    for record in event.get("Records", []):
        message_id = record.get("messageId", "")
        if not isinstance(message_id, str) or not message_id:
            raise ValueError("SQS record requires a messageId for result recovery")
        try:
            import json as _json  # local import keeps module boot cheap

            payload = _json.loads(record.get("body", "{}"))
        except (TypeError, ValueError):
            logger.error(
                "Malformed SQS message body",
                extra={
                    "messageId": message_id,
                    "body": record.get("body"),
                },
            )
            failures.append({"itemIdentifier": message_id})
            continue

        try:
            _process_job_message(payload, context, message_id)
        except Exception as exc:  # pylint: disable=broad-except
            logger.exception(
                "Job worker failed",
                extra={"messageId": message_id, "error": str(exc)},
            )
            failures.append({"itemIdentifier": message_id})

    return {"batchItemFailures": failures}


def _process_job_message(
    payload: Dict[str, Any], context: Any, message_id: Optional[str] = None
) -> None:
    job_id = payload.get("jobId")
    if not job_id:
        logger.error("SQS message missing jobId", extra={"payload": payload})
        return

    task_response = task_table.get_item(Key={"jobId": job_id}, ConsistentRead=True)
    if "Item" not in task_response:
        logger.error("Job not found for queue message", extra={"jobId": job_id})
        return

    job = task_response["Item"]
    human_response = payload.get("humanResponse")
    _execute_task(job, human_response, context, message_id)


def _execute_task(
    job: Dict[str, Any],
    human_response: Optional[str],
    context: Any,
    message_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Run the agent for one turn of this job."""
    job_id = job["jobId"]
    agent_id = job["agentId"]
    session_id = job["sessionId"]
    user_id = job.get("userId")

    # Direct calls without a queue message id have no recovery checkpoint.
    checkpoint = checkpoint_store.load(message_id) if message_id else None
    identity = hashlib.sha256(
        json.dumps(
            [job_id, agent_id, session_id, job["prompt"], human_response],
            ensure_ascii=False,
        ).encode()
    ).hexdigest()
    response_known = False
    try:
        if checkpoint is not None:
            result_text, agent_status, requires_human_input, execution_time = (
                _read_checkpoint_result(checkpoint, identity)
            )
            response_known = True
            if job.get("executionOwner") != message_id:
                return {"status": "superseded", "sessionId": session_id}
        else:
            if message_id and not claim_execution(job, message_id):
                raise RuntimeError("Execution ownership changed; retry with current job")
            result_text, agent_status, requires_human_input, execution_time = _invoke_task(
                job, human_response, mark_busy=not bool(message_id)
            )
            response_known = True
            if message_id:
                checkpoint = {
                    "identity": identity,
                    "text": result_text,
                    "status": agent_status,
                    "requiresHuman": requires_human_input,
                    "executionTime": str(execution_time),
                    "conversationSaved": False,
                }
                checkpoint_store.save(message_id, checkpoint)

        save_source = human_response if human_response else job["prompt"]
        if not checkpoint or not checkpoint.get("conversationSaved", False):
            save_conversation_turn(
                session_id,
                agent_id,
                save_source,
                result_text,
                user_id=user_id,
                turn_id=message_id,
                job_id=job_id if message_id else None,
            )

        return _complete_result(
            job_id,
            session_id,
            message_id,
            result_text,
            agent_status,
            requires_human_input,
            execution_time,
        )

    except Exception as exc:  # pylint: disable=broad-except
        logger.exception(
            "Agent execution failed",
            extra={"jobId": job_id, "error": str(exc)},
        )
        # A transport error can follow remote side effects, and a checkpoint
        # write can fail after execution. Neither is an exactly-once guarantee.
        logger.error(
            "Job persistence failed" if response_known else "Job execution outcome unknown"
        )
        metrics.add_metric(name="JobError", unit=MetricUnit.Count, value=1)
        raise


def _read_checkpoint_result(checkpoint: Any, identity: str):
    """Validate a stored result before ownership or persistence decisions."""
    if (
        not isinstance(checkpoint, dict)
        or checkpoint.get("identity") != identity
        or checkpoint.get("status") not in {"completed", "interrupted", "error"}
        or not isinstance(checkpoint.get("text"), str)
        or not isinstance(checkpoint.get("requiresHuman"), bool)
        or not isinstance(checkpoint.get("conversationSaved"), bool)
    ):
        raise ValueError("Invalid execution checkpoint; manual reconciliation required")
    result_text = checkpoint["text"]
    agent_status = checkpoint["status"]
    requires_human_input = checkpoint["requiresHuman"]
    execution_time = float(checkpoint["executionTime"])
    if not math.isfinite(execution_time) or execution_time < 0:
        raise ValueError("Invalid checkpoint execution time")
    if requires_human_input != (agent_status == "interrupted"):
        raise ValueError("Invalid checkpoint human-input status")
    return result_text, agent_status, requires_human_input, execution_time


def _complete_result(
    job_id: str,
    session_id: str,
    message_id: Optional[str],
    result_text: str,
    agent_status: str,
    requires_human_input: bool,
    execution_time: float,
) -> Dict[str, Any]:
    """Publish under the current owner and return the business response."""
    if message_id and not publish_execution(job_id, message_id, agent_status, result_text):
        return {"status": "superseded", "sessionId": session_id}

    if agent_status == "error":
        if not message_id:
            update_task_status(job_id, "error", result_text)
        metrics.add_metric(name="JobError", unit=MetricUnit.Count, value=1)
        return {
            "status": "error",
            "error": result_text,
            "sessionId": session_id,
        }

    if requires_human_input:
        if not message_id:
            update_task_status(job_id, "interrupted")
            update_task_field(job_id, "requiresAction", True)
        metrics.add_metric(name="JobInterrupted", unit=MetricUnit.Count, value=1)
        return {
            "status": "interrupted",
            "result": result_text,
            "requiresAction": True,
            "sessionId": session_id,
            "executionTime": execution_time,
        }

    if not message_id:
        update_task_status(job_id, "completed")
        update_task_field(job_id, "finalResult", result_text)
        update_task_field(job_id, "requiresAction", False)
    metrics.add_metric(name="JobCompleted", unit=MetricUnit.Count, value=1)
    return {
        "status": "completed",
        "result": result_text,
        "sessionId": session_id,
        "executionTime": execution_time,
    }


def _invoke_task(job: Dict[str, Any], human_response: Optional[str], mark_busy: bool = True):
    job_id, agent_id, session_id = job["jobId"], job["agentId"], job["sessionId"]
    if mark_busy:
        update_task_status(job_id, "busy")
    append_execution_log(job_id, "info", "Job execution started")

    agent_response = agent_table.get_item(Key={"agentId": agent_id})
    if "Item" not in agent_response:
        return "Agent not found", "error", False, 0.0

    agent = agent_response["Item"]
    agent_arn = agent["agentArn"]
    append_execution_log(
        job_id,
        "info",
        f"Agent loaded: {agent.get('agentName', 'Unknown')}",
    )

    prompt = _build_prompt(job, human_response, session_id, agent_id)

    start_time = datetime.utcnow()
    append_execution_log(job_id, "info", "Sending request to agent")

    response = invoke_agent(
        agent_arn=agent_arn,
        session_id=session_id,
        prompt=prompt,
        job_id=job_id,
    )

    result_text, agent_status, requires_human_input = parse_agent_response(response, job_id)

    execution_time = (datetime.utcnow() - start_time).total_seconds()
    return result_text, agent_status, requires_human_input, execution_time


def _build_prompt(
    job: Dict[str, Any],
    human_response: Optional[str],
    session_id: str,
    agent_id: str,
) -> str:
    """Compose the prompt sent to AgentCore for this turn.

    Uses the stored conversation context for continuity, then layers the
    current human response (if this is a continuation) or the original
    job prompt (fresh run) on top.
    """
    original_prompt = job["prompt"]
    conversation_context = load_conversation_context(session_id, agent_id)

    if human_response:
        return (
            "CONVERSATION CONTEXT:\n"
            f"{conversation_context}\n\n"
            f"HUMAN RESPONSE: {human_response}\n\n"
            "Please continue based on the human's response above."
        )
    if conversation_context:
        return (
            f"CONVERSATION CONTEXT:\n{conversation_context}\n\nCURRENT REQUEST: {original_prompt}"
        )
    return original_prompt
