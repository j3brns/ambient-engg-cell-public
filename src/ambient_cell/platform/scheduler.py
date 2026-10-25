# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
import json
import os
from datetime import datetime
from typing import Any, Dict, List
from uuid import uuid4

import boto3
from aws_lambda_powertools import Logger
from botocore.exceptions import ClientError

from ambient_cell.domain.schedule_patterns import dispatched_run

logger = Logger(service="scheduler", level="INFO")

dynamodb = boto3.resource("dynamodb")
sqs_client = boto3.client("sqs")

TASK_REGISTRY_TABLE = os.environ["TASK_REGISTRY_TABLE"]
JOB_EXECUTION_QUEUE_URL = os.environ.get("JOB_EXECUTION_QUEUE_URL", "")
REGION = os.environ["REGION"]


# Get DynamoDB table
task_table = dynamodb.Table(TASK_REGISTRY_TABLE)


def handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Scheduler Lambda function

    This function runs every minute via CloudWatch Events and:
    1. Scans for scheduled jobs that are due to run
    2. Invokes the job execution function for each due job
    3. Updates the next run time for recurring jobs
    """
    logger.append_keys(aws_request_id=getattr(context, "aws_request_id", None))

    try:
        logger.info("Scheduler execution started")

        # Get current time
        now = datetime.utcnow().isoformat()

        # Find jobs that are due to run
        due_tasks = find_due_tasks(now)

        logger.info("Due jobs found", extra={"job_count": len(due_tasks)})

        # Process each due job
        results = []
        for job in due_tasks:
            try:
                result = process_due_task(job, now)
                results.append(result)
            except Exception as e:
                logger.error(
                    "Error processing job",
                    extra={"job_id": job["jobId"], "error_type": type(e).__name__},
                )
                results.append(
                    {"jobId": job["jobId"], "status": "error", "error_type": type(e).__name__}
                )

        logger.info("Scheduler completed", extra={"processed_count": len(results)})

        return {
            "statusCode": 200,
            "body": json.dumps({"processedTasks": len(results), "results": results}),
        }

    except Exception as e:
        logger.error("Scheduler execution failed", extra={"error_type": type(e).__name__})
        return {"statusCode": 500, "body": json.dumps({"error_type": type(e).__name__})}


def find_due_tasks(current_time: str) -> List[Dict[str, Any]]:
    """Find scheduled jobs that are due to run"""
    tasks = []
    start_key = None
    while True:
        response = task_table.query(
            **({"ExclusiveStartKey": start_key} if start_key else {}),
            IndexName="jobType-nextRun-index",
            KeyConditionExpression="jobType = :jobType AND nextRun <= :currentTime",
            FilterExpression="#status IN (:idle, :interrupted) AND schedule.enabled = :enabled",
            ExpressionAttributeNames={"#status": "status"},
            ExpressionAttributeValues={
                ":jobType": "scheduled",
                ":currentTime": current_time,
                ":idle": "idle",
                ":interrupted": "interrupted",
                ":enabled": True,
            },
        )
        tasks.extend(response.get("Items", []))
        start_key = response.get("LastEvaluatedKey")
        if not start_key:
            return tasks


def process_due_task(job: Dict[str, Any], current_time: str) -> Dict[str, Any]:
    """Process a single due job"""
    job_id = job["jobId"]

    if not JOB_EXECUTION_QUEUE_URL:
        raise RuntimeError("JOB_EXECUTION_QUEUE_URL not configured")
    claim = str(uuid4())
    try:
        task_table.update_item(
            Key={"jobId": job_id},
            UpdateExpression="SET #status = :claimed, schedulerClaim = :claim, updatedAt = :now",
            ConditionExpression=(
                "(#status = :idle OR #status = :interrupted) AND "
                "nextRun = :expected AND nextRun <= :now AND schedule.enabled = :enabled"
            ),
            ExpressionAttributeNames={"#status": "status"},
            ExpressionAttributeValues={
                ":claimed": "scheduled_for_execution",
                ":claim": claim,
                ":idle": "idle",
                ":interrupted": "interrupted",
                ":expected": job["nextRun"],
                ":now": current_time,
                ":enabled": True,
            },
        )
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            return {"jobId": job_id, "status": "skipped"}
        raise

    try:
        response = sqs_client.send_message(
            QueueUrl=JOB_EXECUTION_QUEUE_URL,
            MessageBody=json.dumps(
                {"jobId": job_id, "scheduledExecution": True, "scheduledAt": current_time}
            ),
        )
    except Exception:
        # Only release our own claim. Never overwrite a worker or a newer claimant.
        task_table.update_item(
            Key={"jobId": job_id},
            UpdateExpression="SET #status = :previous REMOVE schedulerClaim",
            ConditionExpression="schedulerClaim = :claim AND #status = :claimed",
            ExpressionAttributeNames={"#status": "status"},
            ExpressionAttributeValues={
                ":previous": job["status"],
                ":claim": claim,
                ":claimed": "scheduled_for_execution",
            },
        )
        raise

    # Once SQS accepts the message, a metadata failure must not make it eligible
    # for another enqueue. Delivery and DynamoDB updates are not a transaction.
    schedule = job.get("schedule", {})
    if schedule.get("type") == "recurring":
        next_run = calculate_next_run(schedule)
        if next_run:
            update_next_run(job_id, next_run)
        else:
            disable_task_schedule(job_id)
    return {"jobId": job_id, "status": "scheduled", "messageId": response.get("MessageId")}


def calculate_next_run(schedule: Dict[str, Any]) -> str:
    """Calculate the next run using the shared pattern owner."""
    try:
        return dispatched_run(schedule, datetime.utcnow())
    except Exception as e:
        logger.error("Next run calculation failed", extra={"error_type": type(e).__name__})
        return None


def update_task_status(job_id: str, status: str):
    """Update job status in DynamoDB"""
    try:
        task_table.update_item(
            Key={"jobId": job_id},
            UpdateExpression="SET #status = :status, updatedAt = :updatedAt",
            ExpressionAttributeNames={"#status": "status"},
            ExpressionAttributeValues={
                ":status": status,
                ":updatedAt": datetime.utcnow().isoformat(),
            },
        )
    except Exception as e:
        logger.error("Job status update failed", extra={"error_type": type(e).__name__})


def update_next_run(job_id: str, next_run: str):
    """Update the next run time for a job"""
    task_table.update_item(
        Key={"jobId": job_id},
        UpdateExpression="SET nextRun = :nextRun, schedule.nextRun = :nextRun, updatedAt = :updatedAt",
        ExpressionAttributeValues={
            ":nextRun": next_run,
            ":updatedAt": datetime.utcnow().isoformat(),
        },
    )


def disable_task_schedule(job_id: str):
    """Disable a job's schedule"""
    task_table.update_item(
        Key={"jobId": job_id},
        UpdateExpression="SET schedule.enabled = :enabled, updatedAt = :updatedAt",
        ExpressionAttributeValues={
            ":enabled": False,
            ":updatedAt": datetime.utcnow().isoformat(),
        },
    )
