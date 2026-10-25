"""Pure policy contracts, with no AWS factories or environment configuration."""

import os
import subprocess
import sys

import pytest

from ambient_cell.domain.agent_response import decode_agent_response
from ambient_cell.domain.job_result import read_checkpoint_result, request_identity
from ambient_cell.domain.signal_event_matching import matches_s3_object


def test_domain_imports_without_loading_aws_or_powertools():
    env = {key: value for key, value in os.environ.items() if not key.startswith("AWS_")}
    script = """
import sys
from ambient_cell.domain import agent_response, job_result, schedule_patterns, signal_event_matching
assert 'boto3' not in sys.modules
assert 'aws_lambda_powertools' not in sys.modules
"""
    subprocess.run([sys.executable, "-c", script], check=True, env=env)


@pytest.mark.parametrize(
    "payload,expected",
    [
        (b'{"status":"completed","result":"done"}', ("done", "completed", False)),
        (b'{"status":"interrupted","question":"which?"}', ("which?", "interrupted", True)),
        (b'{"status":"error","error":"failed"}', ("failed", "error", False)),
        (b"not-json", ("not-json", "error", False)),
    ],
)
def test_response_decoding_retains_business_contract(payload, expected):
    assert decode_agent_response(payload) == expected


def test_request_identity_covers_turn_input():
    job = {"jobId": "j", "agentId": "a", "sessionId": "s", "prompt": "hello"}
    assert request_identity(job, None) == request_identity(dict(job), None)
    assert request_identity(job, "yes") != request_identity(job, "no")


@pytest.mark.parametrize(
    "change",
    [
        {"identity": "wrong"},
        {"executionTime": "nan"},
        {"executionTime": "-1"},
        {"status": "interrupted", "requiresHuman": False},
        {"conversationSaved": "true"},
    ],
)
def test_recovery_checkpoint_policy_rejects_invalid_results(change):
    checkpoint = {
        "identity": "request",
        "text": "answer",
        "status": "completed",
        "requiresHuman": False,
        "executionTime": "1.5",
        "conversationSaved": True,
    }
    checkpoint.update(change)
    with pytest.raises(ValueError):
        read_checkpoint_result(checkpoint, "request")


@pytest.mark.parametrize(
    "bucket,key,expected",
    [
        ("bucket", "incoming/file.csv", True),
        ("other", "incoming/file.csv", False),
        ("bucket", "outgoing/file.csv", False),
        ("bucket", "incoming/file.txt", False),
    ],
)
def test_s3_matching_retains_trimmed_bucket_prefix_suffix(bucket, key, expected):
    signal = {
        "configuration": {"bucketName": " bucket ", "prefix": " incoming/ ", "suffix": " .csv "}
    }
    assert matches_s3_object(signal, bucket, key) is expected


def test_injected_worker_import_does_not_construct_aws_clients():
    env = {key: value for key, value in os.environ.items() if not key.startswith("AWS_")}
    for key in ("TASK_REGISTRY_TABLE", "CONVERSATION_STORE_TABLE", "AGENT_REGISTRY_TABLE"):
        env.pop(key, None)
    script = """
import boto3
def forbidden(*args, **kwargs):
    raise AssertionError('worker import constructed an AWS client')
boto3.client = forbidden
boto3.resource = forbidden
from ambient_cell.platform.job_execution.worker import JobWorker
from ambient_cell.platform.job_execution.effects import JobEffects
"""
    subprocess.run([sys.executable, "-c", script], check=True, env=env)
