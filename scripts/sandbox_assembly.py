"""Offline contracts for source-bound infrastructure-only sandbox assemblies."""

import hashlib
import json
import re
from pathlib import Path

from infrastructure.bootstrap_policies import role_path

REGION = "us-east-1"
STACKS = ("amb-sandbox", "amb-sandbox-MultiAgent")
CDK_VERSION = "2.1146.1"


def validate_capacity(resources: dict) -> None:
    """Rehearsal requires no positive reservations or provisioned concurrency."""
    for resource in resources.values():
        properties = resource.get("Properties", {})
        if "ProvisionedConcurrencyConfig" in properties:
            raise ValueError("Provisioned concurrency is outside this rehearsal")
        if resource["Type"] == "AWS::ApplicationAutoScaling::ScalableTarget":
            raise ValueError("Provisioned scaling is outside this rehearsal")
        if resource["Type"] != "AWS::Lambda::Function":
            continue
        if "ReservedConcurrentExecutions" in properties:
            reserved = properties["ReservedConcurrentExecutions"]
            if type(reserved) is not int or reserved != 0:
                raise ValueError("Rehearsal functions must not reserve positive concurrency")


def function_id(resources: dict, name: str, handler: str) -> str:
    matches = [
        logical
        for logical, resource in resources.items()
        if resource["Type"] == "AWS::Lambda::Function"
        and resource.get("Properties", {}).get("FunctionName") == name
        and resource.get("Properties", {}).get("Handler") == handler
    ]
    if len(matches) != 1:
        raise ValueError("Expected exactly one reviewed rehearsal function")
    return matches[0]


def references(value: object, logical: str) -> bool:
    return value in ({"Ref": logical}, {"Fn::GetAtt": [logical, "Arn"]})


def validate_execution_controls(resources: dict) -> None:
    worker = function_id(
        resources, f"{STACKS[0]}-job-execution", "ambient_cell.platform.job_execution.handler"
    )
    reserved = resources[worker]["Properties"].get("ReservedConcurrentExecutions")
    if type(reserved) is not int or reserved != 0:
        raise ValueError(
            "Rehearsal job execution must be explicitly disabled with concurrency zero"
        )
    scheduler = function_id(
        resources, f"{STACKS[0]}-scheduler", "ambient_cell.platform.scheduler.handler"
    )
    queues = [key for key, resource in resources.items() if resource["Type"] == "AWS::SQS::Queue"]
    mappings = [
        r["Properties"]
        for r in resources.values()
        if r["Type"] == "AWS::Lambda::EventSourceMapping"
    ]
    if not mappings or any(
        m.get("Enabled") is not False
        or not references(m.get("FunctionName"), worker)
        or not any(references(m.get("EventSourceArn"), queue) for queue in queues)
        for m in mappings
    ):
        raise ValueError("Rehearsal job event mappings must be explicitly disabled")
    scheduled = [
        r["Properties"]
        for r in resources.values()
        if r["Type"] == "AWS::Events::Rule" and "ScheduleExpression" in r.get("Properties", {})
    ]
    if not scheduled or any(r.get("State") != "DISABLED" for r in scheduled):
        raise ValueError("Rehearsal scheduled rules must be explicitly disabled")
    if not any(
        references(target.get("Arn"), scheduler)
        for rule in scheduled
        for target in rule.get("Targets", [])
    ):
        raise ValueError("Rehearsal scheduler target is missing")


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


def validate_assets(directory: Path, artifacts: dict, account: str) -> None:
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
                    destination["bucketName"] != f"cdk-hnb659fds-assets-{account}-{REGION}"
                    or destination["region"] != REGION
                ):
                    raise ValueError("Unexpected asset publishing destination")


def validate_templates(directory: Path, account: str, boundary_arn: str) -> None:
    manifest = json.loads((directory / "manifest.json").read_text())
    validate_assets(directory, manifest["artifacts"], account)
    stacks = {
        key: value
        for key, value in manifest["artifacts"].items()
        if value["type"] == "aws:cloudformation:stack"
    }
    if set(stacks) != set(STACKS):
        raise ValueError("Unexpected stack set")
    for stack_name, artifact in stacks.items():
        if artifact["environment"] != f"aws://{account}/{REGION}":
            raise ValueError("Wrong assembly account/region")
        filename = artifact["properties"]["templateFile"]
        if Path(filename).name != filename:
            raise ValueError("Unexpected template path")
        resources = json.loads((directory / filename).read_text())["Resources"]
        validate_capacity(resources)
        if stack_name == STACKS[1]:
            validate_execution_controls(resources)
        roles = {key for key, item in resources.items() if item["Type"] == "AWS::IAM::Role"}
        for role in roles:
            if resources[role].get("Properties", {}).get("PermissionsBoundary") != boundary_arn:
                raise ValueError("Mandatory application boundary missing or mismatched")
            if resources[role].get("Properties", {}).get("Path") != role_path(boundary_arn):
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


def seal(directory: Path, revision: str, account: str, boundary_arn: str) -> str:
    validate_templates(directory, account, boundary_arn)
    review = {
        "source_revision": revision,
        "account": account,
        "region": REGION,
        "cdk_version": CDK_VERSION,
        "files": inventory(directory),
    }
    encoded = json.dumps(review, sort_keys=True, separators=(",", ":")).encode()
    (directory / "review.json").write_bytes(encoded)
    return hashlib.sha256(encoded).hexdigest()


def validate_delegated_roles(directory: Path, expected: dict[str, str]) -> None:
    if set(expected) != {"assumeRoleArn", "cloudFormationExecutionRoleArn"}:
        raise ValueError("Both reviewed delegated roles are required")
    artifacts = json.loads((directory / "manifest.json").read_text())["artifacts"]
    for artifact in artifacts.values():
        if artifact["type"] == "aws:cloudformation:stack":
            properties = artifact["properties"]
            for name, arn in expected.items():
                actual = properties.get(name, "").replace("${AWS::Partition}", "aws")
                if actual != arn:
                    raise ValueError("Configured delegated role differs from reviewed assembly")


def verify(
    directory: Path,
    revision: str,
    approved: str,
    account: str,
    boundary_arn: str,
    delegated_roles: dict[str, str],
) -> None:
    if not re.fullmatch(r"[0-9a-f]{64}", approved):
        raise ValueError("Set the reviewed assembly SHA256 in the protected environment")
    encoded = (directory / "review.json").read_bytes()
    review = json.loads(encoded)
    if hashlib.sha256(encoded).hexdigest() != approved:
        raise ValueError("Assembly approval digest does not match")
    expected = (revision, account, REGION, CDK_VERSION)
    if (
        tuple(review[key] for key in ("source_revision", "account", "region", "cdk_version"))
        != expected
    ):
        raise ValueError("Assembly provenance does not match this checkout")
    if inventory(directory) != review["files"]:
        raise ValueError("Assembly files changed since review")
    validate_templates(directory, account, boundary_arn)
    validate_delegated_roles(directory, delegated_roles)
