"""CloudFormation response delivery is bounded and cannot silently accept failure."""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
import urllib3


@pytest.mark.parametrize("status", [200, 204, 302, 500])
def test_cloudformation_delivery_deadline_and_rejection(monkeypatch, status):
    from ambient_cell.platform.frontend_config_handler import send_response

    pool = MagicMock()
    pool.__enter__.return_value = pool
    pool.request.return_value.status = status
    factory = MagicMock(return_value=pool)
    monkeypatch.setattr(urllib3, "PoolManager", factory)
    event = {
        "StackId": "stack",
        "RequestId": "request",
        "LogicalResourceId": "resource",
        "ResponseURL": "https://example.invalid/never-contacted",
    }
    context = SimpleNamespace(log_stream_name="offline")
    if status >= 300:
        with pytest.raises(RuntimeError, match="CloudFormation response rejected"):
            send_response(event, context, "SUCCESS", {"ok": True}, "physical")
    else:
        send_response(event, context, "SUCCESS", {"ok": True}, "physical")
    request = pool.request.call_args.kwargs
    assert request["timeout"].total == 10
    assert request["timeout"].connect_timeout == 3
    assert request["retries"] is False and request["redirect"] is False
    assert json.loads(request["body"])["Data"] == {"ok": True}
    pool.__exit__.assert_called_once()
