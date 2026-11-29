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

import re
from typing import Any, Dict, List, Optional

from aws_lambda_powertools import Logger
from aws_lambda_powertools.metrics import Metrics, MetricUnit

from ambient_cell.domain.job_result import read_checkpoint_result, request_identity
from ambient_cell.platform.job_execution.effects import JobEffects

logger = Logger(service="job-execution", level="INFO", child=True)
metrics = Metrics(namespace="AmbientAgents", service="job-execution")


class JobWorker:
    def __init__(self, effects: JobEffects):
        self.effects = effects

    def handle_sqs_batch(self, event: Dict[str, Any], context: Any) -> Dict[str, Any]:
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
                        "body_bytes": len(str(record.get("body", "")).encode("utf-8")),
                    },
                )
                failures.append({"itemIdentifier": message_id})
                continue

            try:
                self._process_job_message(payload, message_id)
            except Exception as exc:  # pylint: disable=broad-except
                logger.error(
                    "Job worker failed",
                    extra={"messageId": message_id, "error_type": type(exc).__name__},
                )
                failures.append({"itemIdentifier": message_id})

        return {"batchItemFailures": failures}

    def _process_job_message(self, payload: Dict[str, Any], message_id: str) -> None:
        job_id = payload.get("jobId")
        if not job_id:
            logger.error("SQS message missing jobId", extra={"messageId": message_id})
            return

        admission_id = payload.get("handoverAdmissionId")
        valid_admission = (
            isinstance(admission_id, str)
            and re.fullmatch(r"[a-f0-9]{32}", admission_id) is not None
            and len(message_id) <= 128
        )
        fenced_admission_id = None
        if "handoverFenceVersion" in payload:
            version = payload["handoverFenceVersion"]
            if type(version) is not int or version != 1 or not valid_admission:
                raise ValueError("Invalid handover fence envelope")
            fenced_admission_id = admission_id

        if fenced_admission_id is not None and not self.effects.jobs.bind_handover(
            job_id, fenced_admission_id, message_id
        ):
            return
        job = self.effects.jobs.load(job_id)
        if job is None:
            logger.error("Job not found for queue message", extra={"jobId": job_id})
            return

        if valid_admission:
            try:
                self.effects.jobs.observe_handover(job_id, admission_id, message_id)
            except Exception as exc:  # pylint: disable=broad-except
                logger.warning(
                    "Handover receipt observation failed",
                    extra={
                        "handoverAdmissionId": admission_id,
                        "messageId": message_id,
                        "error_type": type(exc).__name__,
                    },
                )
        human_response = payload.get("humanResponse")
        self._execute_task(job, human_response, message_id, admission_id=fenced_admission_id)

    def _execute_task(
        self,
        job: Dict[str, Any],
        human_response: Optional[str],
        message_id: str,
        *,
        admission_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Execute a queue-owned turn with durable known-result recovery."""
        if not isinstance(message_id, str) or not message_id:
            raise ValueError("Execution requires a messageId for ownership and recovery")
        job_id = job["jobId"]
        agent_id = job["agentId"]
        session_id = job["sessionId"]
        user_id = job.get("userId")

        checkpoint = self.effects.checkpoints.load(message_id)
        identity = request_identity(job, human_response)
        response_known = False
        surface = None
        try:
            if checkpoint is not None:
                result_text, agent_status, requires_human_input, execution_time = (
                    read_checkpoint_result(checkpoint, identity)
                )
                response_known = True
                surface = checkpoint.get("clarificationSurface")
                if job.get("executionOwner") != message_id:
                    latest = self.effects.jobs.load(job_id) if admission_id is not None else None
                    if latest is None or latest.get("executionOwner") != message_id:
                        return {"status": "superseded", "sessionId": session_id}
            else:
                self._claim_invocation(job, message_id, identity, admission_id)
                result_text, agent_status, requires_human_input, execution_time, surface = (
                    self._invoke_task(job, human_response)
                )
                response_known = True
                checkpoint = {
                    "identity": identity,
                    "text": result_text,
                    "status": agent_status,
                    "requiresHuman": requires_human_input,
                    "executionTime": str(execution_time),
                    "conversationSaved": False,
                }
                if surface is not None:
                    checkpoint["clarificationSurface"] = surface
                self.effects.checkpoints.save(message_id, checkpoint)

            save_source = human_response if human_response else job["prompt"]
            if not checkpoint["conversationSaved"]:
                self.effects.conversations.save_turn(
                    session_id,
                    agent_id,
                    save_source,
                    result_text,
                    user_id=user_id,
                    turn_id=message_id,
                    job_id=job_id,
                    **({"admission_id": admission_id} if admission_id is not None else {}),
                )

            return self._complete_result(
                job_id,
                session_id,
                message_id,
                result_text,
                agent_status,
                requires_human_input,
                execution_time,
                admission_id=admission_id,
                clarification_surface=surface,
            )

        except Exception as exc:  # pylint: disable=broad-except
            logger.error(
                "Agent execution failed",
                extra={"jobId": job_id, "error_type": type(exc).__name__},
            )
            # A transport error can follow remote side effects, and a checkpoint
            # write can fail after execution. Neither is an exactly-once guarantee.
            logger.error(
                "Job persistence failed" if response_known else "Job execution outcome unknown"
            )
            metrics.add_metric(name="JobError", unit=MetricUnit.Count, value=1)
            raise

    def _claim_invocation(
        self, job: Dict[str, Any], message_id: str, identity: str, admission_id: Optional[str]
    ) -> None:
        # A replaced receipt must fail before creating an invocation marker.
        if admission_id is not None and not self.effects.jobs.claim(
            job, message_id, admission_id=admission_id
        ):
            raise RuntimeError("Handover admission or execution ownership changed")
        if not self.effects.checkpoints.begin(message_id, identity):
            metrics.add_metric(name="ReconciliationRequired", unit=MetricUnit.Count, value=1)
            # Another delivery may have saved a result since the marked checkpoint read.
            if admission_id is None:
                self.effects.jobs.publish(
                    job["jobId"],
                    message_id,
                    "error",
                    "Execution outcome unknown; operator reconciliation required",
                )
            raise RuntimeError("Invocation already admitted; reconciliation required")
        if admission_id is None and not self.effects.jobs.claim(job, message_id):
            raise RuntimeError("Execution ownership changed; reconciliation required")

    def _complete_result(
        self,
        job_id: str,
        session_id: str,
        message_id: str,
        result_text: str,
        agent_status: str,
        requires_human_input: bool,
        execution_time: float,
        *,
        admission_id: Optional[str] = None,
        clarification_surface: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Publish under the current owner and return the business response."""
        if not self.effects.jobs.publish(
            job_id,
            message_id,
            agent_status,
            result_text,
            **({"admission_id": admission_id} if admission_id is not None else {}),
            **({"clarification_surface": clarification_surface} if clarification_surface else {}),
        ):
            return {"status": "superseded", "sessionId": session_id}

        if agent_status == "error":
            metrics.add_metric(name="JobError", unit=MetricUnit.Count, value=1)
            return {
                "status": "error",
                "error": result_text,
                "sessionId": session_id,
            }

        if requires_human_input:
            metrics.add_metric(name="JobInterrupted", unit=MetricUnit.Count, value=1)
            return {
                "status": "interrupted",
                "result": result_text,
                "requiresAction": True,
                "sessionId": session_id,
                "executionTime": execution_time,
            }

        metrics.add_metric(name="JobCompleted", unit=MetricUnit.Count, value=1)
        return {
            "status": "completed",
            "result": result_text,
            "sessionId": session_id,
            "executionTime": execution_time,
        }

    def _invoke_task(self, job: Dict[str, Any], human_response: Optional[str]):
        job_id, agent_id, session_id = job["jobId"], job["agentId"], job["sessionId"]
        self.effects.jobs.append_log(job_id, "info", "Job execution started")

        agent = self.effects.jobs.load_agent(agent_id)
        if agent is None:
            return "Agent not found", "error", False, 0.0, None

        agent_arn = agent["agentArn"]
        self.effects.jobs.append_log(
            job_id,
            "info",
            f"Agent loaded: {agent.get('agentName', 'Unknown')}",
        )

        prompt = self._build_prompt(job, human_response, session_id, agent_id)

        start_time = self.effects.now()
        self.effects.jobs.append_log(job_id, "info", "Sending request to agent")

        result_text, agent_status, requires_human_input, *surface = self.effects.runtime.invoke(
            agent_arn=agent_arn,
            session_id=session_id,
            prompt=prompt,
            job_id=job_id,
        )

        execution_time = (self.effects.now() - start_time).total_seconds()
        return (
            result_text,
            agent_status,
            requires_human_input,
            execution_time,
            next(iter(surface), None),
        )

    def _build_prompt(
        self,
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
        conversation_context = self.effects.conversations.context(session_id, agent_id)

        if human_response:
            return (
                "CONVERSATION CONTEXT:\n"
                f"{conversation_context}\n\n"
                f"HUMAN RESPONSE: {human_response}\n\n"
                "Please continue based on the human's response above."
            )
        if conversation_context:
            return f"CONVERSATION CONTEXT:\n{conversation_context}\n\nCURRENT REQUEST: {original_prompt}"
        return original_prompt
