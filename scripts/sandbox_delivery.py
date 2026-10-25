"""Shared first-deployment rehearsal: prepare, verify, deploy and destroy."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path
from urllib.request import urlopen

from infrastructure.bootstrap_policies import role_path
from scripts.sandbox_reporting import OperationReport

ACCOUNT = os.environ.get("AWS_ACCOUNT_ID", "")
REGION = "us-east-1"
STACKS = ("amb-sandbox", "amb-sandbox-MultiAgent")
CDK_VERSION = "2.1146.1"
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


def inventory(directory: Path) -> dict[str, str]:
    files = {}
    for path in sorted(directory.rglob("*")):
        if path.is_symlink():
            raise ValueError("Assembly must not contain symbolic links")
        if path.is_file() and path != directory / "review.json":
            files[path.relative_to(directory).as_posix()] = hashlib.sha256(
                path.read_bytes()
            ).hexdigest()
    if not files:
        raise ValueError("Empty assembly")
    return files


def validate_assets(directory: Path, artifacts: dict) -> None:
    root = directory.resolve()
    for artifact in artifacts.values():
        if artifact["type"] != "cdk:asset-manifest":
            continue
        filename = artifact["properties"]["file"]
        manifest_path = root / filename
        if not manifest_path.resolve().is_relative_to(root):
            raise ValueError("Asset manifest escapes assembly")
        manifest = json.loads(manifest_path.read_text())
        if manifest.get("dockerImages"):
            raise ValueError("Image publishing is outside this rehearsal")
        for asset in manifest.get("files", {}).values():
            source = asset["source"]
            raw_path = source.get("path")
            if not isinstance(raw_path, str) or not raw_path:
                raise ValueError("Missing asset source path")
            path = Path(raw_path)
            resolved = (manifest_path.parent / path).resolve()
            if (
                "executable" in source
                or resolved == root
                or resolved == root / "review.json"
                or path.is_absolute()
                or not resolved.is_relative_to(root)
                or not resolved.exists()
                or source.get("packaging") not in ("file", "zip")
            ):
                raise ValueError("Asset source must be a sealed local file or directory")
            for destination in asset["destinations"].values():
                if (
                    destination["bucketName"] != f"cdk-hnb659fds-assets-{ACCOUNT}-{REGION}"
                    or destination["region"] != REGION
                ):
                    raise ValueError("Unexpected asset publishing destination")


def validate_templates(directory: Path) -> None:
    manifest = json.loads((directory / "manifest.json").read_text())
    validate_assets(directory, manifest["artifacts"])
    stacks = {
        key: value
        for key, value in manifest["artifacts"].items()
        if value["type"] == "aws:cloudformation:stack"
    }
    if set(stacks) != set(STACKS):
        raise ValueError("Unexpected stack set")
    for artifact in stacks.values():
        if artifact["environment"] != f"aws://{ACCOUNT}/{REGION}":
            raise ValueError("Wrong assembly account/region")
        filename = artifact["properties"]["templateFile"]
        if Path(filename).name != filename:
            raise ValueError("Unexpected template path")
        resources = json.loads((directory / filename).read_text())["Resources"]
        roles = {key for key, item in resources.items() if item["Type"] == "AWS::IAM::Role"}
        for role in roles:
            if resources[role].get("Properties", {}).get("PermissionsBoundary") != boundary():
                raise ValueError("Mandatory application boundary missing or mismatched")
            if resources[role].get("Properties", {}).get("Path") != role_path(boundary()):
                raise ValueError("Application role is outside the dedicated boundary namespace")
            policies = resources[role].get("Properties", {}).get("Policies", [])
            statements = [
                statement
                for policy in policies
                for statement in policy["PolicyDocument"]["Statement"]
            ]
            if not any(
                statement.get("Effect") == "Deny"
                and statement.get("Resource") == "*"
                and set(statement.get("Action", [])) >= {"bedrock:*", "bedrock-agentcore:*"}
                and "Condition" not in statement
                for statement in statements
            ):
                raise ValueError("Inline rehearsal deny missing on application role")


def seal(directory: Path, revision: str) -> str:
    validate_templates(directory)
    review = {
        "source_revision": revision,
        "account": ACCOUNT,
        "region": REGION,
        "cdk_version": CDK_VERSION,
        "files": inventory(directory),
    }
    encoded = json.dumps(review, sort_keys=True, separators=(",", ":")).encode()
    (directory / "review.json").write_bytes(encoded)
    return hashlib.sha256(encoded).hexdigest()


def validate_delegated_roles(directory: Path) -> None:
    expected = {
        "assumeRoleArn": role("CDK_DEPLOY_ROLE_ARN"),
        "cloudFormationExecutionRoleArn": role("CDK_EXECUTION_ROLE_ARN"),
    }
    artifacts = json.loads((directory / "manifest.json").read_text())["artifacts"]
    for artifact in artifacts.values():
        if artifact["type"] == "aws:cloudformation:stack":
            properties = artifact["properties"]
            for name, arn in expected.items():
                actual = properties.get(name, "").replace("${AWS::Partition}", "aws")
                if actual != arn:
                    raise ValueError("Configured delegated role differs from reviewed assembly")


def verify(directory: Path, revision: str, approved: str) -> None:
    if not re.fullmatch(r"[0-9a-f]{64}", approved):
        raise ValueError("Set the reviewed assembly SHA256 in the protected environment")
    encoded = (directory / "review.json").read_bytes()
    review = json.loads(encoded)
    if hashlib.sha256(encoded).hexdigest() != approved:
        raise ValueError("Assembly approval digest does not match")
    expected = (revision, ACCOUNT, REGION, CDK_VERSION)
    if (
        tuple(review[key] for key in ("source_revision", "account", "region", "cdk_version"))
        != expected
    ):
        raise ValueError("Assembly provenance does not match this checkout")
    if inventory(directory) != review["files"]:
        raise ValueError("Assembly files changed since review")
    validate_templates(directory)
    validate_delegated_roles(directory)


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
        print("Reviewed assembly SHA256:", seal(ASSEMBLY, revision))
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


def deploy(cfn, revision: str, report: OperationReport) -> None:
    verify(ASSEMBLY, revision, os.environ.get("SANDBOX_APPROVED_ASSEMBLY_SHA256", ""))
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
    elif args.action == "verify":
        verify(ASSEMBLY, args.revision, os.environ.get("SANDBOX_APPROVED_ASSEMBLY_SHA256", ""))
    else:
        report.checkpoint("identity_check")
        if client("sts").get_caller_identity()["Account"] != ACCOUNT:
            raise ValueError("Wrong AWS account")
        (ROOT / "dist/verification").mkdir(parents=True, exist_ok=True)
        if args.action == "deploy":
            deploy(client("cloudformation"), args.revision, report)
        else:
            destroy(client("cloudformation"), args.confirmation, report)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "verify", "deploy", "destroy"])
    parser.add_argument("--revision", required=True)
    parser.add_argument("--confirmation", default="")
    args = parser.parse_args()
    filename = "sandbox-verify.json" if args.action == "verify" else "sandbox-operation.json"
    report = OperationReport(
        ROOT / "dist/verification" / filename, args.action, args.revision, ACCOUNT
    )
    try:
        execute(args, report)
    except Exception as error:
        report.finish(error)
    else:
        report.finish()
    print(json.dumps(report.data))
    return 0 if report.data["completed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
