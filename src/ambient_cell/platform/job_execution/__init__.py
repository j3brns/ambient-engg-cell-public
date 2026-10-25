# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""
Job execution Lambda entry point.

Two invocation paths land on `handler`:

- API Gateway (`POST /jobs/{jobId}/execute`) - enqueues an SQS message
  and returns 202 immediately. Routed to `api.handle_api_enqueue`.
- SQS event source on `job-execution-queue` - consumes messages, invokes
  AgentCore Runtime, persists results. Routed to `worker.handle_sqs_batch`.

The module is a package so each concern (API/worker/agent client/
conversation store/status updates/response shaping) lives in its own
file. The deployment handler is `ambient_cell.platform.job_execution.handler`.
"""

from __future__ import annotations

from typing import Any, Dict

from aws_lambda_powertools import Logger
from aws_lambda_powertools.metrics import Metrics

from ambient_cell.platform.job_execution.response import api_response

logger = Logger(service="job-execution", level="INFO")
metrics = Metrics(namespace="AmbientAgents", service="job-execution")


def _is_sqs_event(event: Dict[str, Any]) -> bool:
    records = event.get("Records") or []
    return bool(records) and records[0].get("eventSource") == "aws:sqs"


@metrics.log_metrics(capture_cold_start_metric=True)
def handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """Entry dispatch.

    Routes SQS batch events to the worker path and API Gateway events
    to the enqueue path. Anything else is a misconfiguration.
    """
    logger.append_keys(aws_request_id=getattr(context, "aws_request_id", None))
    if _is_sqs_event(event):
        from ambient_cell.platform.job_execution.wiring import build_worker

        return build_worker().handle_sqs_batch(event, context)
    if "httpMethod" in event:
        from ambient_cell.platform.job_execution.api import handle_api_enqueue

        return handle_api_enqueue(event)
    logger.error(
        "Unrecognised event shape",
        extra={"event_keys": list(event.keys())},
    )
    return api_response(400, {"error": "Unsupported event type"})
