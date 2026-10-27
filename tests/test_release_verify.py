"""Real receipt/token filesystem checks and mocked release acceptance boundaries."""

import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts import release_verify as verification

ACCOUNT = "123456789012"
REVISION = "a" * 40
RUNTIME = f"arn:aws:bedrock-agentcore:us-east-1:{ACCOUNT}:runtime/ambient_test-Abc1234567"
STACK = f"arn:aws:cloudformation:us-east-1:{ACCOUNT}:stack/amb-sandbox-MultiAgent/abc-123"
OUTPUTS = {
    "UserInterfaceDomainName": "https://example.cloudfront.net",
    "MultiAgentApiEndpoint": "https://example.execute-api.us-east-1.amazonaws.com/prod",
}
AGENT = "11111111-1111-4111-8111-111111111111"
THREAD = "22222222-2222-4222-8222-222222222222"
SESSION = "33333333-3333-4333-8333-333333333333"
JOB = "44444444-4444-4444-8444-444444444444"


def runtime_reply(text="Hello world", trace=None):
    return {
        "status": "completed",
        "result": text,
        "execution_trace": [] if trace is None else trace,
        "private": "SECRET-provider-body",
    }


def tool_reply():
    observation = {
        "characters": 11,
        "utf8_bytes": 11,
        "words": 2,
        "lines": 1,
        "sha256": hashlib.sha256(b"Hello world").hexdigest(),
    }
    return runtime_reply(
        "Inspected",
        [
            {
                "action": "inspect_text",
                "action_input": "{'tool_input': 'Hello world'}",
                "observation": json.dumps(observation),
                "thought": "SECRET-thought",
            }
        ],
    )


class Report:
    def __init__(self, path):
        self.path = path
        self.phases = []

    def checkpoint(self, phase):
        self.phases.append(phase)


class Runtime:
    def __init__(self):
        self.meta = SimpleNamespace(
            config=SimpleNamespace(
                connect_timeout=5, read_timeout=30, retries={"total_max_attempts": 1}
            )
        )
        self.replies = [runtime_reply(), tool_reply()]
        self.calls = []
        self.streams = []

    def invoke_agent_runtime(self, **kwargs):
        self.calls.append(kwargs)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        stream = io.BytesIO(reply if isinstance(reply, bytes) else json.dumps(reply).encode())
        self.streams.append(stream)
        return {"statusCode": 200, "response": stream}


class Clients:
    def __init__(self):
        self.calls = []
        self.runtime = Runtime()
        self.live = {
            "agentRuntimeArn": RUNTIME,
            "agentRuntimeName": "ambient_test",
            "agentRuntimeVersion": "1",
            "status": "READY",
            "agentRuntimeArtifact": {"code": "sealed"},
        }
        self.endpoint = {"status": "READY", "liveVersion": "1", "targetVersion": "1"}
        self.stack = {
            "StackId": STACK,
            "StackStatus": "CREATE_COMPLETE",
            "Outputs": [{"OutputKey": k, "OutputValue": v} for k, v in OUTPUTS.items()],
        }

    def __call__(self, service):
        self.calls.append(service)
        if service == "bedrock-agentcore":
            return self.runtime
        if service == "bedrock-agentcore-control":
            return SimpleNamespace(
                get_agent_runtime=lambda **kwargs: self.live,
                get_agent_runtime_endpoint=lambda **kwargs: self.endpoint,
            )
        if service == "cloudformation":
            return SimpleNamespace(describe_stacks=self.stacks)
        raise AssertionError("Unexpected service")

    def stacks(self, **kwargs):
        if kwargs["StackName"] == "ambient-agent-runtime":
            return {
                "Stacks": [
                    {
                        "StackStatus": "CREATE_COMPLETE",
                        "Outputs": [{"OutputKey": "AgentRuntimeArn", "OutputValue": RUNTIME}],
                    }
                ]
            }
        return {"Stacks": [self.stack]}


class ReleaseVerificationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.directory = self.root / "packet"
        self.directory.mkdir()
        self.report = Report(self.root / "reports/operation.json")
        self.clients = Clients()
        self.token = self.root / "private-token"
        self.token.write_text("SECRET.private.token")
        self.token.chmod(0o600)
        self.packet = {
            "stage": "runtime",
            "source_revision": REVISION,
            "account": ACCOUNT,
            "region": "us-east-1",
            "config": {
                "runtime_name": "ambient_test",
                "model_id": "amazon.nova-lite-v1:0",
                "guardrail_id": "guardrail123",
                "guardrail_version": "1",
            },
            "runtime": {"review": "review.json", "zip_sha256": "b" * 64},
            "snapshots": {"amb-sandbox-MultiAgent": {"stack_id": STACK}},
            "files": {},
        }
        self.review = {
            "source_revision": REVISION,
            "model_id": "amazon.nova-lite-v1:0",
            "guardrail_arn": f"arn:aws:bedrock:us-east-1:{ACCOUNT}:guardrail/guardrail123",
            "guardrail_version": "1",
            "zip_sha256": "b" * 64,
        }
        self.write_review()

    def write_review(self):
        raw = json.dumps(self.review).encode()
        (self.directory / "review.json").write_bytes(raw)
        self.packet["files"]["review.json"] = hashlib.sha256(raw).hexdigest()

    def run_verification(self, invoke=False, token=None):
        return verification.verify_features(
            self.directory, self.packet, self.clients, self.report, token, invoke
        )

    def application(self):
        self.packet["stage"] = "application"
        self.packet["runtime"].update(arn=RUNTIME, observed=dict(self.clients.live))

    def get(self, url, token=""):
        if url.endswith(".net/"):
            return 200, "text/html", b'<div id="root"></div><script src="/assets/main.js"></script>'
        if "/assets/" in url:
            return 200, "text/javascript", b"app"
        if token:
            return 200, "application/json", b'{"agents":[],"jobs":[],"threads":[]}'
        return 401, "application/json", b"{}"

    def test_runtime_default_never_invokes(self):
        result = self.run_verification()
        self.assertFalse(result["accepted"])
        self.assertFalse(result["failed"])
        self.assertFalse(self.clients.calls)
        self.assertEqual(result["outcome"], "incomplete")

    def test_two_explicit_calls_use_selected_runtime_and_safe_receipt(self):
        intermediate = []
        persist = verification._persist

        def capture(report, result):
            intermediate.append(json.dumps(result))
            persist(report, result)

        with patch.object(verification, "_persist", side_effect=capture):
            result = self.run_verification(True)
        self.assertTrue(result["accepted"])
        self.assertFalse(result["full_application_acceptance"])
        self.assertEqual(len(self.clients.runtime.calls), 2)
        sessions = set()
        for call in self.clients.runtime.calls:
            self.assertEqual(call["agentRuntimeArn"], RUNTIME)
            self.assertEqual(call["qualifier"], "DEFAULT")
            self.assertGreaterEqual(len(call["runtimeSessionId"]), 33)
            sessions.add(call["runtimeSessionId"])
        self.assertEqual(len(sessions), 2)
        self.assertTrue(all(s.closed for s in self.clients.runtime.streams))
        receipt = self.report.path.parent / "operational-features.json"
        self.assertEqual(json.loads(receipt.read_text()), result)
        self.assertNotIn("SECRET", receipt.read_text())
        self.assertTrue(intermediate)
        self.assertTrue(all("SECRET" not in value for value in intermediate))
        self.assertTrue(all("execution_trace" not in value for value in intermediate))

    def test_wrong_model_and_wrong_runtime_never_invoke(self):
        self.review["model_id"] = "wrong-model"
        self.write_review()
        self.assertTrue(self.run_verification(True)["failed"])
        self.assertFalse(self.clients.calls)
        self.review["model_id"] = "amazon.nova-lite-v1:0"
        self.write_review()
        self.application()
        self.packet["runtime"]["arn"] = RUNTIME.replace(ACCOUNT, "999999999999")
        with patch.object(verification, "get", side_effect=self.get):
            self.assertTrue(self.run_verification(True, self.token)["failed"])
        self.assertFalse(self.clients.runtime.calls)

    def test_runtime_endpoint_version_and_artifact_mismatch_stop_calls(self):
        self.clients.endpoint["targetVersion"] = "2"
        self.assertTrue(self.run_verification(True)["failed"])
        self.assertFalse(self.clients.runtime.calls)
        self.clients.endpoint["targetVersion"] = "1"
        self.clients.live.pop("agentRuntimeVersion")
        self.assertTrue(self.run_verification(True)["failed"])

    def test_missing_or_wrong_tool_observation_is_failure(self):
        self.clients.runtime.replies[1] = runtime_reply("11 characters", [])
        result = self.run_verification(True)
        self.assertFalse(result["accepted"])
        self.assertTrue(result["failed"])
        self.assertEqual(result["outcome"], "failed")

    def test_timeout_retains_original_category_without_response_or_retry(self):
        self.clients.runtime.replies[0] = TimeoutError("SECRET token and URL")
        result = self.run_verification(True)
        self.assertEqual(len(self.clients.runtime.calls), 1)
        self.assertEqual(result["checks"][-1]["error_type"], "TimeoutError")
        self.assertEqual(result["outcome"], "incomplete")
        self.assertNotIn("SECRET", json.dumps(result))
        self.assertEqual(result["attempted"], ["runtime-hello"])

    def test_unbounded_sdk_configuration_fails_before_paid_request(self):
        self.clients.runtime.meta.config.retries = {"total_max_attempts": 2}
        self.assertTrue(self.run_verification(True)["failed"])
        self.assertFalse(self.clients.runtime.calls)

    def test_invalid_or_oversized_runtime_response_closes_stream(self):
        for raw in [b"SECRET not JSON", b"x" * (verification.MAX_RESPONSE + 1)]:
            with self.subTest(raw_size=len(raw)):
                self.clients = Clients()
                self.clients.runtime.replies[0] = raw
                result = self.run_verification(True)
                self.assertTrue(result["failed"])
                self.assertTrue(self.clients.runtime.streams[0].closed)
                self.assertEqual(len(self.clients.runtime.calls), 1)
                self.assertNotIn("SECRET", json.dumps(result))

    def test_token_must_be_private_regular_bounded_and_outside_artifacts(self):
        self.application()
        self.token.chmod(0o644)
        self.assertTrue(self.run_verification(token=self.token)["failed"])
        self.token.chmod(0o600)
        self.token.write_text("SECRET" * 3000)
        self.assertTrue(self.run_verification(token=self.token)["failed"])
        self.token.write_text("SECRET.private.token")
        link = self.root / "token-link"
        link.symlink_to(self.token)
        self.assertTrue(self.run_verification(token=link)["failed"])
        self.assertTrue(self.run_verification(token=self.directory / "review.json")["failed"])
        self.assertFalse(self.clients.calls)
        self.assertNotIn(
            "SECRET", (self.report.path.parent / "operational-features.json").read_text()
        )

    def test_application_without_token_records_public_passes_and_auth_skips(self):
        self.application()
        with patch.object(verification, "get", side_effect=self.get):
            result = self.run_verification(True)
        self.assertEqual(sum(c.get("skipped", False) for c in result["checks"]), 4)
        self.assertFalse(result["accepted"])
        self.assertFalse(result["failed"])
        self.assertFalse(self.clients.runtime.calls)

    def test_authenticated_read_only_never_creates_objects_or_calls_model(self):
        self.application()
        with (
            patch.object(verification, "get", side_effect=self.get),
            patch.object(verification, "_http", side_effect=AssertionError("Unexpected write")),
        ):
            result = self.run_verification(token=self.token)
        self.assertTrue(result["authenticated_complete"])
        self.assertFalse(result["accepted"])
        self.assertFalse(self.clients.runtime.calls)

    def api(self, method, url, token, payload=None):
        self.http_calls.append((method, url))
        self.assertEqual(token, "SECRET.private.token")
        if method == "POST" and url.endswith("/agents"):
            self.agent_label = payload["agentName"]
            return 201, {"agentId": AGENT, **payload}
        if method == "GET" and url.endswith("/agents/" + AGENT):
            return 200, {"status": "active", "agentArn": RUNTIME, "agentName": self.agent_label}
        if method == "POST" and url.endswith("/chats"):
            return 201, {"threadId": THREAD, "sessionId": SESSION, **payload}
        if method == "POST" and url.endswith("/messages"):
            return 202, {}
        if method == "GET" and url.endswith("/chats/" + THREAD):
            return 200, {"status": "idle", "agentId": AGENT, "sessionId": SESSION}
        if "/conversations/" in url:
            return 200, {"agentId": AGENT, "messages": [{"type": "ai", "content": "Hello world"}]}
        if method == "POST" and url.endswith("/jobs"):
            self.job_label = payload["jobName"]
            return 201, {"jobId": JOB, **payload}
        if method == "POST" and url.endswith("/execute"):
            self.job_executed = True
            return 202, {}
        if method == "GET" and url.endswith("/jobs/" + JOB):
            return 200, {
                "agentId": AGENT,
                "jobName": self.job_label,
                "status": "completed" if getattr(self, "job_executed", False) else "idle",
                "finalResult": "Hello world",
            }
        raise AssertionError("Unexpected route")

    def test_application_opt_in_checks_chat_and_queue_but_not_all_tools(self):
        self.application()
        self.http_calls = []
        with (
            patch.object(verification, "get", side_effect=self.get),
            patch.object(verification, "_http", side_effect=self.api),
        ):
            result = self.run_verification(True, self.token)
        self.assertTrue(result["accepted"])
        self.assertFalse(result["full_application_acceptance"])
        self.assertEqual(
            result["test_objects"], {"agent_id": AGENT, "thread_id": THREAD, "job_id": JOB}
        )
        self.assertEqual(len(self.clients.runtime.calls), 2)
        self.assertEqual(sum(method == "POST" for method, _ in self.http_calls), 5)
        self.assertNotIn("SECRET", json.dumps(result))
        self.assertFalse(any(method == "DELETE" for method, _ in self.http_calls))

    def test_job_timeout_keeps_identifiers_and_does_not_reexecute_or_cleanup(self):
        self.application()
        self.http_calls = []
        clock = [0.0]

        def api(method, url, token, payload=None):
            code, body = self.api(method, url, token, payload)
            if (
                method == "GET"
                and url.endswith("/jobs/" + JOB)
                and getattr(self, "job_executed", False)
            ):
                return 200, {"status": "busy"}
            return code, body

        with (
            patch.object(verification, "get", side_effect=self.get),
            patch.object(verification, "_http", side_effect=api),
            patch.object(verification.time, "monotonic", side_effect=lambda: clock[0]),
            patch.object(
                verification.time,
                "sleep",
                side_effect=lambda delay: clock.__setitem__(0, clock[0] + delay),
            ),
        ):
            result = self.run_verification(True, self.token)
        self.assertFalse(result["accepted"])
        self.assertFalse(result["invocation_complete"])
        self.assertEqual(result["outcome"], "incomplete")
        self.assertEqual(result["test_objects"]["job_id"], JOB)
        self.assertEqual(sum(url.endswith("/execute") for _, url in self.http_calls), 1)
        self.assertFalse(any(method == "DELETE" for method, _ in self.http_calls))

    def test_eventual_chat_reads_wait_for_persisted_reply_without_resending(self):
        self.application()
        self.http_calls = []
        observed = [0]

        def api(method, url, token, payload=None):
            code, body = self.api(method, url, token, payload)
            if "/conversations/" in url:
                observed[0] += 1
                if observed[0] == 1:
                    return 404, {}
                if observed[0] == 2:
                    return 200, {"agentId": AGENT, "messages": []}
            return code, body

        with (
            patch.object(verification, "get", side_effect=self.get),
            patch.object(verification, "_http", side_effect=api),
            patch.object(verification.time, "sleep"),
        ):
            result = self.run_verification(True, self.token)
        self.assertTrue(result["accepted"])
        self.assertEqual(observed[0], 3)
        self.assertEqual(
            sum(method == "POST" and url.endswith("/messages") for method, url in self.http_calls),
            1,
        )

    def test_storage_failure_does_not_trigger_any_aws_call(self):
        with patch.object(verification, "_persist", side_effect=OSError("SECRET filesystem")):
            result = self.run_verification(True)
        self.assertTrue(result["reporting_error"])
        self.assertTrue(result["failed"])
        self.assertFalse(self.clients.calls)
        self.assertNotIn("SECRET", json.dumps(result))


if __name__ == "__main__":
    unittest.main()
