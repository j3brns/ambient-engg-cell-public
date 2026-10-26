"""Shared first-deployment rehearsal: prepare, verify, deploy and destroy."""

import argparse
import json
import os
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path
from urllib.request import urlopen

from scripts.sandbox_assembly import CDK_VERSION, REGION, STACKS, seal, verify
from scripts.sandbox_reporting import OperationReport, run_reported

ACCOUNT = os.environ.get("AWS_ACCOUNT_ID", "")
ROOT = Path(__file__).resolve().parents[1]
ASSEMBLY = ROOT / "dist/sandbox-assembly"


def role(variable: str) -> str:
    value = os.environ.get(variable, "")
    if not re.fullmatch(rf"arn:aws:iam::{ACCOUNT}:role/[A-Za-z0-9_+=,.@/-]+", value):
        raise ValueError(f"Configure {variable} for the expected account")
    return value


def boundary() -> str:
    value = os.environ.get("APPLICATION_PERMISSIONS_BOUNDARY_ARN", "")
    if not re.fullmatch(rf"arn:aws:iam::{ACCOUNT}:policy/[A-Za-z0-9_+=,.@/-]+", value):
        raise ValueError("Configure APPLICATION_PERMISSIONS_BOUNDARY_ARN in the expected account")
    return value


def run(arguments: list[str], timeout: int = 1200, **kwargs) -> None:
    kwargs.setdefault("stdout", subprocess.PIPE)
    kwargs.setdefault("stderr", subprocess.PIPE)
    subprocess.run(arguments, cwd=ROOT, check=True, timeout=timeout, **kwargs)


def offline_run(arguments: list[str], **kwargs) -> None:
    environment = dict(kwargs.pop("env", os.environ))
    for name in (
        "AWS_ACCESS_KEY_ID",
        "AWS_SECRET_ACCESS_KEY",
        "AWS_SESSION_TOKEN",
        "AWS_PROFILE",
        "AWS_DEFAULT_PROFILE",
        "AWS_WEB_IDENTITY_TOKEN_FILE",
        "AWS_ROLE_ARN",
        "AWS_CONTAINER_CREDENTIALS_FULL_URI",
        "AWS_CONTAINER_CREDENTIALS_RELATIVE_URI",
        "AWS_CONTAINER_AUTHORIZATION_TOKEN",
        "AWS_CONTAINER_AUTHORIZATION_TOKEN_FILE",
        "AWS_SECURITY_TOKEN",
    ):
        environment.pop(name, None)
    environment.update(
        {
            "AWS_EC2_METADATA_DISABLED": "true",
            "AWS_CONFIG_FILE": os.devnull,
            "AWS_SHARED_CREDENTIALS_FILE": os.devnull,
            "AWS_ENDPOINT_URL": "http://127.0.0.1:9",
        }
    )
    run(arguments, env=environment, **kwargs)


def prepare_bootstrap_review() -> None:
    inputs = ROOT / "dist/bootstrap-inputs"
    inputs.mkdir(parents=True, exist_ok=True)
    standard = inputs / "standard.yml"
    with standard.open("w", encoding="utf-8") as output:
        offline_run(
            ["npx", "--yes", f"aws-cdk@{CDK_VERSION}", "bootstrap", "--show-template"],
            stdout=output,
        )
    archive = inputs / "schemas.zip"
    with urlopen(
        "https://schema.cloudformation.us-east-1.amazonaws.com/CloudformationSchema.zip", timeout=30
    ) as response:
        data = response.read(8_000_001)
    if len(data) > 8_000_000:
        raise ValueError("Provider schema archive exceeds reviewed input limit")
    archive.write_bytes(data)
    offline_run(
        [
            sys.executable,
            "-m",
            "infrastructure.bootstrap_review",
            "--assembly",
            str(ASSEMBLY),
            "--standard-template",
            str(standard),
            "--schemas",
            str(archive),
            "--account",
            ACCOUNT,
            "--caller-arn",
            role("BOOTSTRAP_DEPLOY_CALLER_ARN"),
            "--boundary-arn",
            boundary(),
        ]
    )


def prepare(revision: str, report: OperationReport) -> None:
    role("BOOTSTRAP_DEPLOY_CALLER_ARN")
    email = os.environ.get("SANDBOX_TEST_EMAIL", "")
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise ValueError("Set SANDBOX_TEST_EMAIL to the approved test user's email")
    if ASSEMBLY.exists():
        raise ValueError("Use a fresh output directory for preparation")
    config = ROOT / "infrastructure/config.yml"
    if config.exists():
        raise ValueError("Refusing to overwrite local infrastructure config")
    config.write_text(
        json.dumps(
            {
                "stack_name": STACKS[0],
                "cloudfront_cache_disable": False,
                "disable_agent_execution": True,
                "enable_api_tracing": False,
                "application_permissions_boundary_arn": boundary(),
                "retain_data_on_delete": False,
                "monitoring": {"alert_email": email, "enable_cloudwatch_alerts": True},
                "cognito": {"users": [email]},
            }
        )
    )
    try:
        report.checkpoint("frontend_dependencies")
        offline_run(["npm", "--prefix", "frontend", "ci"])
        report.checkpoint("frontend_audit")
        offline_run(["npm", "--prefix", "frontend", "audit", "--audit-level=moderate"])
        report.checkpoint("frontend_build")
        offline_run(["npm", "--prefix", "frontend", "run", "build"])
        report.checkpoint("synthesis")
        offline_run(
            [
                "npx",
                "--yes",
                f"aws-cdk@{CDK_VERSION}",
                "synth",
                "--no-lookups",
                "--output",
                str(ASSEMBLY),
            ],
            env={
                **os.environ,
                "CDK_DEFAULT_ACCOUNT": ACCOUNT,
                "CDK_DEFAULT_REGION": REGION,
                "AWS_EC2_METADATA_DISABLED": "true",
            },
        )
        report.checkpoint("seal_assembly")
        print("Reviewed assembly SHA256:", seal(ASSEMBLY, revision, ACCOUNT, boundary()))
        report.assembly(ASSEMBLY)
        report.checkpoint("bootstrap_packet")
        prepare_bootstrap_review()
    finally:
        config.unlink()


def client(service: str):
    import boto3
    from botocore.config import Config

    return boto3.client(
        service,
        region_name=REGION,
        config=Config(connect_timeout=5, read_timeout=30, retries={"total_max_attempts": 2}),
    )


def existing(cfn, name: str) -> dict | None:
    from botocore.exceptions import ClientError

    try:
        return cfn.describe_stacks(StackName=name)["Stacks"][0]
    except ClientError as error:
        detail = error.response["Error"]
        if detail["Code"] == "ValidationError" and "does not exist" in detail.get("Message", ""):
            return None
        raise


def wait_for_stack(cfn, stack_id: str, goal: str, deadline: float, report: OperationReport) -> None:
    while time.monotonic() < deadline:
        stack = existing(cfn, stack_id)
        report.observe(stack=stack or {"StackStatus": "ABSENT"})
        if time.monotonic() >= deadline:
            break
        if stack is None:
            if goal == "DELETE_COMPLETE":
                return
            raise RuntimeError("Created stack disappeared")
        status = stack["StackStatus"]
        if status == goal:
            return
        if status not in ("REVIEW_IN_PROGRESS", "CREATE_IN_PROGRESS", "DELETE_IN_PROGRESS"):
            raise RuntimeError("Stack reached an unexpected or failed state; inspect events")
        time.sleep(min(20, max(0, deadline - time.monotonic())))
    raise TimeoutError("Observation deadline; inspect AWS before retrying")


def deploy(cfn, report: OperationReport) -> None:
    report.checkpoint("stack_preflight")
    for name in STACKS:
        report.stack(name)
        stack = existing(cfn, name)
        report.observe(stack=stack or {"StackStatus": "ABSENT"})
        if stack:
            raise ValueError("First rehearsal only: existing stacks require separate review")
    report.checkpoint("assume_deploy_role")
    credentials = client("sts").assume_role(
        RoleArn=role("CDK_DEPLOY_ROLE_ARN"),
        RoleSessionName="ambient-reviewed-create",
        DurationSeconds=3600,
    )["Credentials"]
    import boto3
    from botocore.config import Config

    deployment = boto3.client(
        "cloudformation",
        region_name=REGION,
        config=Config(connect_timeout=5, read_timeout=15, retries={"total_max_attempts": 1}),
        aws_access_key_id=credentials["AccessKeyId"],
        aws_secret_access_key=credentials["SecretAccessKey"],
        aws_session_token=credentials["SessionToken"],
    )
    deadline = time.monotonic() + 3000
    try:
        for stack in STACKS:
            change_name = f"ambient-create-{uuid.uuid4().hex}"
            report.stack(stack, change_name)
            report.checkpoint("prepare_change_set")
            run(
                [
                    "npx",
                    "--yes",
                    f"aws-cdk@{CDK_VERSION}",
                    "deploy",
                    stack,
                    "--exclusively",
                    "--app",
                    str(ASSEMBLY),
                    "--require-approval",
                    "never",
                    "--ci",
                    "--method",
                    "prepare-change-set",
                    "--change-set-name",
                    change_name,
                ],
                timeout=max(1, int(deadline - time.monotonic())),
            )
            change = deployment.describe_change_set(StackName=stack, ChangeSetName=change_name)
            report.observe(change=change)
            reserved = deployment.describe_stacks(StackName=change["StackId"])["Stacks"][0]
            report.observe(stack=reserved)
            if (
                reserved["StackStatus"] != "REVIEW_IN_PROGRESS"
                or change["Status"] != "CREATE_COMPLETE"
            ):
                raise ValueError("Only a new, unexecuted stack reservation may execute")
            if time.monotonic() >= deadline:
                raise TimeoutError("Deployment observation deadline; inspect reserved stack")
            report.checkpoint("execute_change_set")
            deployment.execute_change_set(
                StackName=change["StackId"], ChangeSetName=change["ChangeSetId"]
            )
            report.checkpoint("wait_create")
            wait_for_stack(deployment, change["StackId"], "CREATE_COMPLETE", deadline, report)
    except Exception:
        report.diagnostics(deployment)
        raise


def destroy(cfn, confirmation: str, report: OperationReport) -> None:
    if confirmation != f"DELETE {STACKS[0]} {ACCOUNT}":
        raise ValueError("Exact sandbox deletion confirmation required")
    stacks = [existing(cfn, name) for name in reversed(STACKS)]
    execution_role = role("CDK_EXECUTION_ROLE_ARN")
    if any(stack and stack.get("RoleARN") != execution_role for stack in stacks):
        raise ValueError("Reviewed CloudFormation execution role required on existing stacks")
    deadline = time.monotonic() + 3000
    for name, stack in zip(reversed(STACKS), stacks, strict=True):
        report.stack(name)
        report.observe(stack=stack or {"StackStatus": "ABSENT"})
        if not stack:
            print("Application stack already absent")
            continue
        stack_id = stack["StackId"]
        if time.monotonic() >= deadline:
            raise TimeoutError("Cleanup observation deadline; inspect remaining stack state")
        try:
            report.checkpoint("delete_stack")
            cfn.delete_stack(StackName=stack_id)
            report.checkpoint("wait_delete")
            wait_for_stack(cfn, stack_id, "DELETE_COMPLETE", deadline, report)
        except Exception:
            report.diagnostics(cfn)
            raise
        print("Deleted application stack:", stack_id)


def execute(args, report: OperationReport) -> None:
    report.checkpoint("preflight")
    report.assembly(ASSEMBLY)
    if not re.fullmatch(r"[0-9]{12}", ACCOUNT):
        raise ValueError("Configure AWS_ACCOUNT_ID")
    if not re.fullmatch(r"[0-9a-f]{40}", args.revision):
        raise ValueError("Exact source commit required")
    if args.action == "prepare":
        prepare(args.revision, report)
    elif args.action in {"verify", "deploy"}:
        verify(
            ASSEMBLY,
            args.revision,
            os.environ.get("SANDBOX_APPROVED_ASSEMBLY_SHA256", ""),
            ACCOUNT,
            boundary(),
            {
                "assumeRoleArn": role("CDK_DEPLOY_ROLE_ARN"),
                "cloudFormationExecutionRoleArn": role("CDK_EXECUTION_ROLE_ARN"),
            },
        )
    if args.action in {"deploy", "destroy"}:
        report.checkpoint("identity_check")
        if client("sts").get_caller_identity()["Account"] != ACCOUNT:
            raise ValueError("Wrong AWS account")
        (ROOT / "dist/verification").mkdir(parents=True, exist_ok=True)
        if args.action == "deploy":
            deploy(client("cloudformation"), report)
        else:
            destroy(client("cloudformation"), args.confirmation, report)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "verify", "deploy", "destroy"])
    parser.add_argument("--revision", required=True)
    parser.add_argument("--confirmation", default="")
    args = parser.parse_args()
    filename = "sandbox-verify.json" if args.action == "verify" else "sandbox-operation.json"
    return run_reported(
        ROOT / "dist/verification" / filename,
        args.action,
        args.revision,
        ACCOUNT,
        lambda report: execute(args, report),
    )


if __name__ == "__main__":
    raise SystemExit(main())
