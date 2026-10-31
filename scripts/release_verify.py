"""Bounded release acceptance; paid calls and owned test records require explicit opt-in."""

import hashlib
import json
import os
import re
import stat
import time
import uuid
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, build_opener

from scripts.check_deployment import NoRedirect, endpoint, get, smoke
from scripts.sandbox_reporting import error_kind

MAX_RESPONSE = 65_536
HELLO = "Hello world"
HELLO_PROMPT = 'Reply exactly "Hello world". Do not call any tools.'
TOOL_PROMPT = 'Call inspect_text exactly once on exactly "Hello world", then report its result.'
ARN = r"arn:aws:bedrock-agentcore:us-east-1:([0-9]{12}):runtime/([A-Za-z][A-Za-z0-9_]{0,47})-[A-Za-z0-9]+"


def _persist(report, result: dict) -> None:
    path = report.path.parent / "operational-features.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def _json_file(directory: Path, relative: str, files: dict | None = None) -> dict:
    name = Path(relative)
    if name.is_absolute() or ".." in name.parts:
        raise ValueError("Unreviewed verification input path")
    path = directory.resolve()
    for part in name.parts:
        path /= part
        if path.is_symlink():
            raise ValueError("Verification input must not use symlinks")
    with path.open("rb") as stream:
        raw = stream.read(2_000_001)
    if len(raw) > 2_000_000 or (
        files is not None and files.get(relative) != hashlib.sha256(raw).hexdigest()
    ):
        raise ValueError("Verification input changed")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("Malformed verification input")
    return value


def _session_token(path: Path | None) -> str:
    if path is None:
        return ""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        metadata = os.fstat(stream.fileno())
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_mode & 0o077:
            raise ValueError("Session token file must be private and regular")
        if metadata.st_uid != os.getuid() or not 0 < metadata.st_size <= 16_384:
            raise ValueError("Invalid session token file")
        raw = stream.read(16_385)
    token = raw.decode("ascii").strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]+", token):
        raise ValueError("Invalid session token")
    return token


def _model_binding(directory: Path, packet: dict) -> None:
    config = packet["config"]
    if (
        packet["region"] != "us-east-1"
        or not re.fullmatch(r"[0-9]{12}", packet["account"])
        or config["model_id"] != "amazon.nova-lite-v1:0"
        or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,47}", config["runtime_name"])
    ):
        raise ValueError("Unreviewed runtime or model selection")
    review = _json_file(directory, packet["runtime"]["review"], packet["files"])
    expected = {
        "source_revision": packet["source_revision"],
        "model_id": config["model_id"],
        "guardrail_arn": f"arn:aws:bedrock:us-east-1:{packet['account']}:guardrail/{config['guardrail_id']}",
        "guardrail_version": config["guardrail_version"],
        "zip_sha256": packet["runtime"]["zip_sha256"],
    }
    if any(review.get(key) != value for key, value in expected.items()):
        raise ValueError("Runtime package does not match selected model/source")


def _runtime_target(directory: Path, packet: dict, clients) -> str:
    _model_binding(directory, packet)
    if packet["stage"] == "application":
        arn = packet["runtime"]["arn"]
    else:
        stack = clients("cloudformation").describe_stacks(StackName="ambient-agent-runtime")[
            "Stacks"
        ][0]
        if stack["StackStatus"] not in ("CREATE_COMPLETE", "UPDATE_COMPLETE"):
            raise ValueError("Runtime stack is not ready")
        outputs = {item["OutputKey"]: item["OutputValue"] for item in stack["Outputs"]}
        from scripts.release_settings import runtime_output_arn

        arn = runtime_output_arn(outputs, packet["account"], packet["region"])
    match = re.fullmatch(ARN, arn)
    if not match or match.groups() != (packet["account"], packet["config"]["runtime_name"]):
        raise ValueError("Runtime identity differs from approved selection")
    runtime_id = arn.rsplit("/", 1)[-1]
    control = clients("bedrock-agentcore-control")
    live = control.get_agent_runtime(agentRuntimeId=runtime_id)
    endpoint_state = control.get_agent_runtime_endpoint(
        agentRuntimeId=runtime_id, endpointName="DEFAULT"
    )
    if (
        live.get("agentRuntimeArn") != arn
        or live.get("agentRuntimeName") != packet["config"]["runtime_name"]
        or not isinstance(live.get("agentRuntimeVersion"), str)
        or not re.fullmatch(r"[1-9][0-9]*", live["agentRuntimeVersion"])
        or live.get("status") != "READY"
        or endpoint_state.get("status") != "READY"
        or endpoint_state.get("liveVersion") != live.get("agentRuntimeVersion")
        or endpoint_state.get("targetVersion") not in (None, live.get("agentRuntimeVersion"))
    ):
        raise ValueError("Selected runtime and DEFAULT endpoint are not ready")
    observed = packet["runtime"].get("observed")
    if observed and live.get("agentRuntimeArtifact") != observed.get("agentRuntimeArtifact"):
        raise ValueError("Runtime artifact changed since review")
    return arn


def _bounded_client(clients):
    client = clients("bedrock-agentcore")
    config = client.meta.config
    if (
        not isinstance(config.connect_timeout, (int, float))
        or not 0 < config.connect_timeout <= 10
        or not isinstance(config.read_timeout, (int, float))
        or not 0 < config.read_timeout <= 60
        or config.retries.get("total_max_attempts") != 1
    ):
        raise ValueError("Paid verification requires bounded timeouts and no SDK retry")
    return client


def _invoke(client, arn: str, prompt: str) -> dict:
    session = f"release-smoke-{uuid.uuid4()}"
    response = client.invoke_agent_runtime(
        agentRuntimeArn=arn,
        qualifier="DEFAULT",
        runtimeSessionId=session,
        contentType="application/json",
        payload=json.dumps({"prompt": prompt, "session_id": session}).encode(),
    )
    stream = response["response"]
    try:
        raw = stream.read(MAX_RESPONSE + 1)
    finally:
        stream.close()
    if response.get("statusCode") != 200 or len(raw) > MAX_RESPONSE:
        raise ValueError("Runtime verification response was invalid")
    value = json.loads(raw)
    if not isinstance(value, dict) or value.get("status") != "completed":
        raise ValueError("Runtime verification did not complete")
    return value


def _runtime_smoke(clients, arn: str, report, result: dict) -> None:
    checks = result["checks"]
    client = _bounded_client(clients)
    report.checkpoint("invoke_smoke")
    result["attempted"].append("runtime-hello")
    _persist(report, result)
    hello = _invoke(client, arn, HELLO_PROMPT)
    passed = hello.get("result") == HELLO and hello.get("execution_trace") == []
    checks.append({"check": "runtime-hello", "passed": passed})
    _persist(report, result)
    if not passed:
        return
    report.checkpoint("invoke_smoke")
    result["attempted"].append("runtime-inspect-text")
    _persist(report, result)
    response = _invoke(client, arn, TOOL_PROMPT)
    trace = response.get("execution_trace")
    passed = isinstance(trace, list) and len(trace) == 1 and isinstance(trace[0], dict)
    if passed:
        expected = {
            "characters": 11,
            "utf8_bytes": 11,
            "words": 2,
            "lines": 1,
            "sha256": hashlib.sha256(HELLO.encode()).hexdigest(),
        }
        passed = trace[0].get("action") == "inspect_text"
        try:
            passed = passed and json.loads(trace[0].get("observation", "")) == expected
        except (TypeError, ValueError):
            passed = False
    checks.append({"check": "runtime-inspect-text", "passed": passed})
    _persist(report, result)


def _application_outputs(packet: dict, clients) -> dict:
    snapshot = packet["snapshots"]["amb-sandbox-MultiAgent"]
    if not re.fullmatch(
        rf"arn:aws:cloudformation:us-east-1:{packet['account']}:stack/amb-sandbox-MultiAgent/[A-Za-z0-9-]+",
        snapshot["stack_id"],
    ):
        raise ValueError("Unreviewed application stack")
    stack = clients("cloudformation").describe_stacks(StackName=snapshot["stack_id"])["Stacks"][0]
    if stack["StackId"] != snapshot["stack_id"] or stack["StackStatus"] not in (
        "CREATE_COMPLETE",
        "UPDATE_COMPLETE",
    ):
        raise ValueError("Application stack identity or readiness changed")
    return {item["OutputKey"]: item["OutputValue"] for item in stack["Outputs"]}


def _http(method: str, url: str, token: str, payload: dict | None = None) -> tuple[int, dict]:
    headers = {"Authorization": token, "Content-Type": "application/json"}
    request = Request(
        url,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers=headers,
        method=method,
    )
    try:
        response = build_opener(NoRedirect()).open(request, timeout=10)
    except HTTPError as error:
        response = error
    with response:
        raw = response.read(MAX_RESPONSE + 1)
        if len(raw) > MAX_RESPONSE or "application/json" not in response.headers.get(
            "Content-Type", ""
        ):
            raise ValueError("Invalid application verification response")
        value = json.loads(raw)
        if not isinstance(value, dict):
            raise ValueError("Invalid application verification object")
        return response.code, value


def _request(method: str, base: str, path: str, token: str, expected: int, payload=None) -> dict:
    code, value = _http(method, base + path, token, payload)
    if code != expected:
        raise ValueError("Application verification request failed")
    return value


def _identifier(value: dict, key: str) -> str:
    raw = value.get(key)
    if not isinstance(raw, str) or str(uuid.UUID(raw)) != raw:
        raise ValueError("Invalid owned verification identifier")
    return raw


def _wait_for(base: str, path: str, token: str, state: str, deadline: float, ready=None) -> dict:
    for _ in range(30):
        if time.monotonic() >= deadline:
            break
        code, value = _http("GET", base + path, token)
        if code not in (200, 404):
            raise ValueError("Application observation failed")
        if code == 200 and value.get("status") == state and (ready is None or ready(value)):
            return value
        if value.get("status") in ("error", "interrupted", "awaiting_human"):
            raise ValueError("Application verification reached a failed or interrupted state")
        time.sleep(min(2, max(0, deadline - time.monotonic())))
    raise TimeoutError("Application verification outcome remains incomplete")


def _conversation_ready(base: str, token: str, session_id: str, agent_id: str) -> bool:
    code, value = _http("GET", base + f"/conversations/{session_id}", token)
    if code not in (200, 404):
        raise ValueError("Conversation observation failed")
    return (
        code == 200
        and value.get("agentId") == agent_id
        and any(
            m.get("type") == "ai" and m.get("content") == HELLO
            for m in value.get("messages", [])
            if isinstance(m, dict)
        )
    )


def _application_smoke(outputs: dict, arn: str, token: str, report, result: dict) -> None:
    base = endpoint(outputs["MultiAgentApiEndpoint"], ".amazonaws.com")
    if not re.fullmatch(
        r"https://[a-z0-9]+\.execute-api\.us-east-1\.amazonaws\.com/[A-Za-z0-9_-]+", base
    ):
        raise ValueError("Unexpected application endpoint")
    report.checkpoint("application_smoke")
    result["attempt_id"] = str(uuid.uuid4())
    result["attempted"].append("application-register-agent")
    _persist(report, result)
    label = f"release-smoke-{result['attempt_id']}"
    agent = _request(
        "POST",
        base,
        "/agents",
        token,
        201,
        {
            "agentName": label,
            "agentArn": arn,
            "agentType": "user_initiated",
            "description": "Explicit release verification; retained for reconciliation",
        },
    )
    agent_id = _identifier(agent, "agentId")
    result["test_objects"] = {"agent_id": agent_id}
    _persist(report, result)
    if agent.get("agentArn") != arn or agent.get("agentName") != label:
        raise ValueError("Created verification agent differs from selected runtime")
    _wait_for(
        base,
        f"/agents/{agent_id}",
        token,
        "active",
        time.monotonic() + 60,
        lambda value: value.get("agentArn") == arn and value.get("agentName") == label,
    )
    result["attempted"].append("application-create-chat")
    _persist(report, result)
    thread = _request("POST", base, "/chats", token, 201, {"agentId": agent_id, "title": label})
    thread_id, session_id = _identifier(thread, "threadId"), _identifier(thread, "sessionId")
    result["test_objects"]["thread_id"] = thread_id
    _persist(report, result)
    if thread.get("agentId") != agent_id:
        raise ValueError("Created verification thread differs from owned agent")
    _wait_for(
        base,
        f"/chats/{thread_id}",
        token,
        "idle",
        time.monotonic() + 60,
        lambda value: value.get("agentId") == agent_id and value.get("sessionId") == session_id,
    )
    report.checkpoint("application_smoke")
    result["attempted"].append("application-chat-hello")
    _persist(report, result)
    _request("POST", base, f"/chats/{thread_id}/messages", token, 202, {"message": HELLO_PROMPT})
    _wait_for(
        base,
        f"/chats/{thread_id}",
        token,
        "idle",
        time.monotonic() + 60,
        lambda value: _conversation_ready(base, token, session_id, agent_id),
    )
    result["checks"].append({"check": "application-chat-hello", "passed": True})
    _persist(report, result)
    _job_smoke(base, token, agent_id, label, report, result)


def _job_smoke(base: str, token: str, agent_id: str, label: str, report, result: dict) -> None:
    result["attempted"].append("application-create-job")
    _persist(report, result)
    job = _request(
        "POST",
        base,
        "/jobs",
        token,
        201,
        {
            "agentId": agent_id,
            "jobName": label,
            "prompt": HELLO_PROMPT,
            "jobType": "user_initiated",
        },
    )
    job_id = _identifier(job, "jobId")
    result["test_objects"]["job_id"] = job_id
    _persist(report, result)
    if job.get("agentId") != agent_id or job.get("jobType") != "user_initiated":
        raise ValueError("Created verification job differs from owned agent")
    _wait_for(
        base,
        f"/jobs/{job_id}",
        token,
        "idle",
        time.monotonic() + 60,
        lambda value: value.get("agentId") == agent_id and value.get("jobName") == label,
    )
    report.checkpoint("application_smoke")
    result["attempted"].append("application-queued-job-hello")
    _persist(report, result)
    _request("POST", base, f"/jobs/{job_id}/execute", token, 202, {})
    job = _wait_for(base, f"/jobs/{job_id}", token, "completed", time.monotonic() + 60)
    result["checks"].append(
        {
            "check": "application-queued-job-hello",
            "passed": job.get("agentId") == agent_id and job.get("finalResult") == HELLO,
        }
    )
    _persist(report, result)


def verify_features(
    directory: Path,
    packet: dict,
    clients,
    report,
    token_file: Path | None = None,
    invoke_smoke: bool = False,
) -> dict:
    """Verify scoped features; never accept untested tools, schedules or handovers."""
    result = {
        "stage": packet.get("stage")
        if packet.get("stage") in ("runtime", "application")
        else "invalid",
        "checks": [],
        "attempted": [],
        "accepted": False,
        "failed": False,
        "outcome": "incomplete",
        "authenticated_complete": False,
        "invocation_complete": False,
        "full_application_acceptance": False,
    }
    checks = result["checks"]
    try:
        if type(invoke_smoke) is not bool or packet.get("stage") not in ("runtime", "application"):
            raise ValueError("Invalid feature verification mode")
        report.checkpoint("verify_features")
        _persist(report, result)
        if token_file is not None and (
            token_file.resolve().is_relative_to(directory.resolve())
            or token_file.resolve().is_relative_to(report.path.parent.resolve())
        ):
            raise ValueError("Session tokens must be outside retained artifact directories")
        token = _session_token(token_file)
        _model_binding(directory, packet)
        outputs = None
        if packet["stage"] == "application":
            outputs = _application_outputs(packet, clients)
            smoke(outputs, token, request=get, results=checks)
            _persist(report, result)
            result["authenticated_complete"] = bool(token) and all(c.get("passed") for c in checks)
        if not invoke_smoke or (outputs is not None and not result["authenticated_complete"]):
            checks.append({"check": "paid-invocation-smoke", "skipped": True})
        else:
            arn = _runtime_target(directory, packet, clients)
            _runtime_smoke(clients, arn, report, result)
            if outputs is not None and all(c.get("passed") for c in checks):
                _application_smoke(outputs, arn, token, report, result)
            result["invocation_complete"] = all(c.get("passed") for c in checks)
        result["accepted"] = bool(checks) and all(c.get("passed") for c in checks)
    except Exception as error:
        checks.append(
            {"check": "feature-verification", "passed": False, "error_type": error_kind(error)}
        )
    result["failed"] = any(c.get("passed") is False for c in checks)
    if result["accepted"]:
        result["outcome"] = "passed"
    elif result["failed"] and not any("error_type" in c for c in checks):
        result["outcome"] = "failed"
    result["untested"] = ["human-handover", "s3-tools", "signals", "scheduled-jobs"]
    try:
        _persist(report, result)
    except OSError:
        result.update(failed=True, accepted=False, outcome="incomplete", reporting_error=True)
    return result
