"""Atomic ownership contract tests; all DynamoDB calls are mocked."""

from unittest.mock import Mock

import pytest
from botocore.exceptions import ClientError


@pytest.fixture
def status(monkeypatch):
    from ambient_cell.platform.job_execution import status

    monkeypatch.setattr(status, "task_table", Mock())
    return status


def test_claim_compares_observed_owner(status):
    assert status.claim_execution({"jobId": "j", "executionOwner": "m1"}, "m2")
    request = status.task_table.update_item.call_args.kwargs
    assert request["ConditionExpression"] == "executionOwner = :previous"
    assert request["ExpressionAttributeValues"][":previous"] == "m1"
    assert request["ExpressionAttributeValues"][":owner"] == "m2"


@pytest.mark.parametrize("state", ["completed", "interrupted", "error"])
def test_all_terminal_fields_publish_in_one_owner_conditioned_write(status, state):
    assert status.publish_execution("j", "m", state, "answer")
    request = status.task_table.update_item.call_args.kwargs
    assert request["ConditionExpression"] == "executionOwner = :owner"
    assert "requiresAction = :action" in request["UpdateExpression"]
    assert request["ExpressionAttributeValues"][":action"] == (state == "interrupted")
    if state == "completed":
        assert "finalResult = :text" in request["UpdateExpression"]


def test_publish_rejects_new_owner_without_overwriting(status):
    status.task_table.update_item.side_effect = ClientError(
        {"Error": {"Code": "ConditionalCheckFailedException"}}, "UpdateItem"
    )
    assert status.publish_execution("j", "m1", "interrupted", "question") is False


def test_storage_error_is_not_misclassified_as_superseded(status):
    status.task_table.update_item.side_effect = OSError("database")
    with pytest.raises(OSError):
        status.publish_execution("j", "m1", "completed", "answer")
