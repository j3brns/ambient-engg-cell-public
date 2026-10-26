"""Read-only AWS sandbox smoke checks; no deployment or application writes."""

import argparse
import json
import os
import re
from datetime import datetime, timezone
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def aws(region: str, *arguments: str) -> dict:
    import boto3
    from botocore.config import Config
    from botocore.exceptions import BotoCoreError, ClientError

    service, operation, *options = arguments
    try:
        client = boto3.client(
            service,
            region_name=region,
            config=Config(connect_timeout=5, read_timeout=15, retries={"total_max_attempts": 2}),
        )
        if operation == "get-caller-identity":
            return client.get_caller_identity()
        return client.describe_stacks(StackName=options[1])
    except (BotoCoreError, ClientError) as error:
        raise RuntimeError("AWS read failed") from error


def endpoint(value: str, suffix: str) -> str:
    parsed = urlsplit(value)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or not parsed.hostname.endswith(suffix)
        or parsed.port not in (None, 443)
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("Unexpected deployment endpoint")
    return value.rstrip("/")


def get(url: str, token: str = "") -> tuple[int, str, bytes]:
    headers = {"Authorization": token} if token else {}
    request = Request(url, headers=headers, method="GET")
    try:
        response = build_opener(NoRedirect()).open(request, timeout=15)
    except HTTPError as error:
        response = error
    with response:
        body = response.read(2_000_001)
        if len(body) > 2_000_000:
            raise ValueError("Response exceeds smoke-check size limit")
        return response.code, response.headers.get("Content-Type", ""), body


def smoke(outputs: dict, token: str, request=get, results: list | None = None) -> list[dict]:
    frontend = endpoint(outputs["UserInterfaceDomainName"], ".cloudfront.net")
    api = endpoint(outputs["MultiAgentApiEndpoint"], ".amazonaws.com")
    if not re.fullmatch(
        r"https://[a-z0-9]+\.execute-api\.us-east-1\.amazonaws\.com/[A-Za-z0-9_-]+", api
    ):
        raise ValueError("Unexpected API Gateway endpoint")
    results = [] if results is None else results
    status, content_type, body = request(frontend + "/")
    html = body.decode("utf-8")
    results.append(
        {
            "check": "frontend",
            "passed": status == 200 and "text/html" in content_type and '<div id="root"' in html,
        }
    )
    assets = sorted(set(re.findall(r'(?:src|href)=["\'](/assets/[^"\']+)["\']', html)))
    results.append({"check": "frontend-assets-present", "passed": bool(assets)})
    if len(assets) > 20:
        raise ValueError("Frontend asset inventory exceeds smoke-check limit")
    for asset in assets:
        # Only same-origin build assets; reject URL interpretation changes.
        if not re.fullmatch(r"/assets/[A-Za-z0-9_./-]+\.(?:js|css)", asset):
            raise ValueError("Unexpected frontend asset path")
        code, kind, data = request(frontend + asset)
        results.append(
            {
                "check": "frontend-asset",
                "passed": code == 200 and bool(data) and "text/html" not in kind,
            }
        )
    for route in ("agents", "jobs", "chats"):
        code, _, _ = request(f"{api}/{route}")
        results.append({"check": f"anonymous-{route}", "passed": code in (401, 403)})
        if token:
            code, kind, data = request(f"{api}/{route}", token)
            valid = code == 200 and "application/json" in kind
            if valid:
                payload = json.loads(data)
                key = {"agents": "agents", "jobs": "jobs", "chats": "threads"}[route]
                valid = isinstance(payload, dict) and isinstance(payload.get(key), list)
            results.append({"check": f"authenticated-{route}", "passed": valid})
        else:
            results.append({"check": f"authenticated-{route}", "skipped": True})
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--region", default="us-east-1", choices=["us-east-1"])
    parser.add_argument(
        "--stack", default="amb-sandbox-MultiAgent", choices=["amb-sandbox-MultiAgent"]
    )
    parser.add_argument("--revision", required=True)
    parser.add_argument("--mode", choices=["basic", "authenticated"], default="authenticated")
    parser.add_argument("--token-file", type=Path)
    parser.add_argument("--report", type=Path, default=Path("dist/verification/deployment.json"))
    args = parser.parse_args()
    report = {
        "started_at": datetime.now(timezone.utc).isoformat(),
        "source_revision": args.revision,
        "region": args.region,
        "stack": args.stack,
        "mode": args.mode,
        "authenticated_complete": False,
        "checks": [],
        "accepted": False,
    }
    try:
        if args.mode == "basic" and args.token_file:
            raise ValueError("Basic mode does not accept a session token")
        if args.mode == "authenticated" and not args.token_file:
            raise ValueError("Authenticated mode requires a session token file")
        account = os.environ.get("AWS_ACCOUNT_ID", "")
        if not re.fullmatch(r"[0-9]{12}", account):
            raise ValueError("Configure AWS_ACCOUNT_ID")
        identity = aws(args.region, "sts", "get-caller-identity")
        if identity["Account"] != account:
            raise ValueError("Wrong AWS account")
        report["account"] = identity["Account"]
        stack = aws(args.region, "cloudformation", "describe-stacks", "--stack-name", args.stack)[
            "Stacks"
        ][0]
        if stack["StackStatus"] not in ("CREATE_COMPLETE", "UPDATE_COMPLETE"):
            raise ValueError("Stack is not ready")
        outputs = {item["OutputKey"]: item["OutputValue"] for item in stack["Outputs"]}
        token = args.token_file.read_text().strip() if args.token_file else ""
        if args.token_file and (not token or any(c.isspace() for c in token)):
            raise ValueError("Invalid session token file")
        smoke(outputs, token, results=report["checks"])
        required = [
            item
            for item in report["checks"]
            if args.mode == "authenticated" or not item["check"].startswith("authenticated-")
        ]
        report["accepted"] = bool(required) and all(item.get("passed", False) for item in required)
        report["authenticated_complete"] = args.mode == "authenticated" and report["accepted"]
        report["scope"] = "HTTP smoke only; revision is source identity, not deployed provenance"
    except (
        OSError,
        HTTPException,
        ValueError,
        KeyError,
        IndexError,
        RuntimeError,
    ) as error:
        report["error_type"] = type(error).__name__
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n")
    print(f"Deployment smoke accepted: {report['accepted']}; report: {args.report}")
    return 0 if report["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
