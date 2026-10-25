"""Build an offline bootstrap review packet; never provision or attach policies."""

import argparse
import copy
import hashlib
import json
import re
import zipfile
from pathlib import Path

import yaml

CLI_VERSION = "2.1146.1"
STANDARD_SHA256 = "ed382e6eaab4bfddfe9b4fdb5a81fed0dfb7cc1dc6118fb11c41a0381377e89f"
STORAGE = ("amb-sandbox", "amb-sandbox-MultiAgent")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def schema_inventory(archive: Path) -> dict:
    schemas = {}
    with zipfile.ZipFile(archive) as package:
        entries = package.infolist()
        if len(entries) > 10000 or sum(item.file_size for item in entries) > 128_000_000:
            raise ValueError("Unexpected schema archive size")
        for entry in entries:
            if entry.filename.endswith(".json"):
                schema = json.loads(package.read(entry))
                name = schema["typeName"]
                if name in schemas:
                    raise ValueError("Duplicate resource provider schema")
                schemas[name] = schema
    return schemas


def requirements(assembly: Path, schemas: dict, account: str) -> dict:
    manifest = json.loads((assembly / "manifest.json").read_text())
    resources = {}
    templates = {}
    for name, artifact in manifest["artifacts"].items():
        if artifact["type"] != "aws:cloudformation:stack":
            continue
        if artifact["environment"] != f"aws://{account}/us-east-1":
            raise ValueError("Application assembly target mismatch")
        if name not in STORAGE:
            raise ValueError("Unexpected application stack")
        filename = artifact["properties"]["templateFile"]
        if Path(filename).name != filename:
            raise ValueError("Template path must remain inside assembly")
        path = assembly / filename
        templates[filename] = sha256(path)
        for logical_id, resource in json.loads(path.read_text())["Resources"].items():
            resources.setdefault(resource["Type"], []).append(f"{name}/{logical_id}")
    if len(templates) != 2:
        raise ValueError("Both application templates required")
    result = {}
    for kind, instances in sorted(resources.items()):
        handlers = schemas.get(kind, {}).get("handlers", {})
        actions = sorted(
            {
                permission
                for handler in handlers.values()
                for permission in handler.get("permissions", [])
            }
        )
        result[kind] = {
            "resources": instances,
            "handler_actions": actions,
            "schema_actions_missing": not bool(actions),
            "resource_scope_review_required": True,
        }
    return {"templates": templates, "resource_types": result}


def custom_template(standard: dict, account: str, callers: list[str]) -> dict:
    if not re.fullmatch(r"[0-9]{12}", account) or not callers:
        raise ValueError("Expected account and explicit deployment callers required")
    for arn in callers:
        if not re.fullmatch(rf"arn:aws:iam::{account}:role/[A-Za-z0-9_+=,.@/-]+", arn):
            raise ValueError("Deployment caller must be an exact role in the expected account")
    template = copy.deepcopy(standard)
    resources = template["Resources"]
    parameters = template["Parameters"]
    parameters["SandboxExecutionPolicyArn"] = {
        "Type": "String",
        "Description": "Separately reviewed custom execution policy; no default",
        "AllowedPattern": rf"arn:aws:iam::{account}:policy/[A-Za-z0-9_+=,.@/-]+",
    }
    resources["CloudFormationExecutionRole"]["Properties"]["ManagedPolicyArns"] = [
        {"Ref": "SandboxExecutionPolicyArn"}
    ]
    # No AdministratorAccess fallback survives anywhere in the generated template.
    for name in ("DeploymentActionRole", "FilePublishingRole"):
        resources[name]["Properties"]["AssumeRolePolicyDocument"] = {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Effect": "Allow",
                    "Action": ["sts:AssumeRole", "sts:TagSession"],
                    "Principal": {"AWS": callers},
                }
            ],
        }
    # Unused role paths retain no positive trust, so defaults cannot expand access.
    for name in ("LookupRole", "ImagePublishingRole"):
        resources[name]["Properties"]["AssumeRolePolicyDocument"] = {
            "Version": "2012-10-17",
            "Statement": [
                {"Effect": "Deny", "Action": "sts:AssumeRole", "Principal": {"AWS": callers}}
            ],
        }
    restrict_deployment_role(resources, account)
    # A custom policy is mandatory; unused standard knobs cannot create a hidden fallback.
    parameters["CloudFormationExecutionPolicies"]["Description"] = "Unused by this reviewed variant"
    if "AdministratorAccess" in json.dumps(template):
        raise ValueError("Unexpected administrator fallback")
    template["Description"] = (
        "Sandbox bootstrap REVIEW DRAFT; execution policy commissioning incomplete"
    )
    return template


def restrict_deployment_role(resources: dict, account: str) -> None:
    deployment = resources["DeploymentActionRole"]["Properties"]
    statements = deployment["Policies"][0]["PolicyDocument"]["Statement"]
    retained = []
    for statement in statements:
        sid = statement.get("Sid", "")
        if sid in (
            "PipelineCrossAccountArtifactsBucket",
            "PipelineCrossAccountArtifactsKey",
            "Refactor",
        ):
            continue
        if sid == "CliPermissions":
            statement["Action"] = ["sts:GetCallerIdentity"]
        if sid == "DeployPermissions":
            statement["Resource"] = [
                f"arn:aws:cloudformation:us-east-1:{account}:stack/{name}/*" for name in STORAGE
            ]
            statement["Resource"].append(
                f"arn:aws:cloudformation:us-east-1:{account}:changeSet/ambient-create-*/*"
            )
        retained.append(statement)
    retained.append(
        {
            "Sid": "DenyDirectStackDeletion",
            "Effect": "Deny",
            "Action": ["cloudformation:DeleteStack", "cloudformation:UpdateTerminationProtection"],
            "Resource": "*",
        }
    )
    deployment["ManagedPolicyArns"] = []
    retained.append(
        {
            "Sid": "ReadSandboxStackStatus",
            "Effect": "Allow",
            "Action": [
                "cloudformation:DescribeStacks",
                "cloudformation:DescribeStackEvents",
                "cloudformation:DescribeStackResources",
                "cloudformation:ListStackResources",
                "cloudformation:DescribeChangeSet",
                "cloudformation:GetTemplate",
                "cloudformation:GetTemplateSummary",
            ],
            "Resource": [
                f"arn:aws:cloudformation:us-east-1:{account}:stack/{name}/*" for name in STORAGE
            ]
            + [f"arn:aws:cloudformation:us-east-1:{account}:changeSet/ambient-create-*/*"],
        }
    )
    deployment["Policies"][0]["PolicyDocument"]["Statement"] = retained


def packet(
    assembly: Path, standard_path: Path, archive: Path, account: str, callers: list[str]
) -> dict:
    standard_bytes = standard_path.read_bytes().decode("utf-8-sig").replace("\r\n", "\n").encode()
    if hashlib.sha256(standard_bytes).hexdigest() != STANDARD_SHA256:
        raise ValueError("Bootstrap template does not match pinned CLI output")
    template = custom_template(yaml.safe_load(standard_path.read_text()), account, callers)
    inventory = requirements(assembly, schema_inventory(archive), account)
    return {
        "template": template,
        "review": {
            "ready_to_apply": False,
            "cli_version": CLI_VERSION,
            "standard_sha256": sha256(standard_path),
            "schema_archive_sha256": sha256(archive),
            **inventory,
            "blocking_reviews": [
                "Scope handler action inventory to resources and relevant properties; it is not an IAM policy",
                "Deploy role direct DeleteStack is denied; change-set updates may still remove resources",
                "Review required app/helper role boundary and enforce it on all roles before deployment",
                "Review provider dependencies and exceptions for metadata/custom resource service tokens",
                "Validate generated template and final IAM policy with AWS under the human SSO identity",
                "Review retained bootstrap ECR/assets/KMS resources and their cleanup/cost ownership",
                "Regenerate and approve the exact application assembly after boundary changes",
            ],
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assembly", type=Path, required=True)
    parser.add_argument("--standard-template", type=Path, required=True)
    parser.add_argument("--schemas", type=Path, required=True)
    parser.add_argument("--account", required=True)
    parser.add_argument("--caller-arn", action="append", required=True)
    parser.add_argument("--output", type=Path, default=Path("dist/bootstrap-review"))
    args = parser.parse_args()
    result = packet(
        args.assembly, args.standard_template, args.schemas, args.account, args.caller_arn
    )
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "bootstrap-template.review.yml").write_text(
        yaml.safe_dump(result["template"], sort_keys=False)
    )
    (args.output / "execution-permissions.review.json").write_text(
        json.dumps(result["review"], indent=2) + "\n"
    )
    print("Review packet generated; ready_to_apply=false. No AWS API called.")


if __name__ == "__main__":
    main()
