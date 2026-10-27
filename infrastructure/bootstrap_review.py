"""Build an offline bootstrap review packet; never provision or attach policies."""

import argparse
import copy
import hashlib
import json
import re
import shutil
import zipfile
from pathlib import Path

import yaml

from infrastructure.agent_access import build_platform_policies, validate_review_access
from infrastructure.bootstrap_policies import role_path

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


def collect_resources(path: Path, name: str, boundary_arn: str, resources: dict) -> int:
    bounded_roles = 0
    for logical_id, resource in json.loads(path.read_text())["Resources"].items():
        if resource["Type"] == "AWS::IAM::Role":
            if resource.get("Properties", {}).get("PermissionsBoundary") != boundary_arn:
                raise ValueError("Assembly role missing the expected immutable boundary")
            if resource.get("Properties", {}).get("Path") != role_path(boundary_arn):
                raise ValueError("Assembly role outside dedicated boundary namespace")
            bounded_roles += 1
        resources.setdefault(resource["Type"], []).append(f"{name}/{logical_id}")
    return bounded_roles


def requirements(assembly: Path, schemas: dict, account: str, boundary_arn: str) -> dict:
    manifest = json.loads((assembly / "manifest.json").read_text())
    resources = {}
    templates = {}
    bounded_roles = 0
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
        bounded_roles += collect_resources(path, name, boundary_arn, resources)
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
    if not bounded_roles:
        raise ValueError("Application role inventory is empty")
    return {"templates": templates, "resource_types": result, "bounded_roles": bounded_roles}


def custom_template(
    standard: dict,
    account: str,
    callers: list[str],
    boundary_arn: str,
    agent_runtime_arn: str | None = None,
    agent_caller_role_arns: dict[str, str] | None = None,
) -> dict:
    if not re.fullmatch(r"[0-9]{12}", account) or not callers:
        raise ValueError("Expected account and explicit deployment callers required")
    for arn in callers:
        if not re.fullmatch(rf"arn:aws:iam::{account}:role/[A-Za-z0-9_+=,.@/-]+", arn):
            raise ValueError("Deployment caller must be an exact role in the expected account")
    template = copy.deepcopy(standard)
    resources = template["Resources"]
    parameters = template["Parameters"]
    policies = build_platform_policies(
        account, boundary_arn, agent_runtime_arn, agent_caller_role_arns
    )
    policy_path, policy_name = (
        boundary_arn.split(":policy/", 1)[1].rsplit("/", 1)
        if "/" in boundary_arn.split(":policy/", 1)[1]
        else ("", boundary_arn.split(":policy/", 1)[1])
    )
    resources["SandboxApplicationBoundary"] = {
        "Type": "AWS::IAM::ManagedPolicy",
        "Properties": {
            "ManagedPolicyName": policy_name,
            "Path": f"/{policy_path}/" if policy_path else "/",
            "PolicyDocument": policies["application_boundary"],
        },
    }
    execution_refs = []
    for index, document in enumerate(policies["execution_policies"], 1):
        logical_id = f"SandboxExecutionPolicy{index}"
        resources[logical_id] = {
            "Type": "AWS::IAM::ManagedPolicy",
            "Properties": {
                "ManagedPolicyName": f"{policy_name[:80]}-execution-{hashlib.sha256(boundary_arn.encode()).hexdigest()[:10]}-{index}",
                "Path": f"/{policy_path}/" if policy_path else "/",
                "PolicyDocument": document,
            },
        }
        execution_refs.append({"Ref": logical_id})
    resources["CloudFormationExecutionRole"]["Properties"]["ManagedPolicyArns"] = execution_refs
    parameters["FileAssetsBucketKmsKeyId"]["Default"] = "AWS_MANAGED_KEY"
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
        "Sandbox bootstrap candidate; explicit AWS validation and approval required"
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
        if statement.get("Action") == "iam:PassRole":
            statement["Condition"] = {
                "StringEquals": {"iam:PassedToService": "cloudformation.amazonaws.com"}
            }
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
    assembly: Path,
    standard_path: Path,
    archive: Path,
    account: str,
    callers: list[str],
    boundary_arn: str,
    agent_runtime_arn: str | None = None,
    agent_caller_role_arns: dict[str, str] | None = None,
) -> dict:
    standard_bytes = standard_path.read_bytes().decode("utf-8-sig").replace("\r\n", "\n").encode()
    if hashlib.sha256(standard_bytes).hexdigest() != STANDARD_SHA256:
        raise ValueError("Bootstrap template does not match pinned CLI output")
    template = custom_template(
        yaml.safe_load(standard_path.read_text()),
        account,
        callers,
        boundary_arn,
        agent_runtime_arn,
        agent_caller_role_arns,
    )
    inventory = requirements(assembly, schema_inventory(archive), account, boundary_arn)
    seal_path = assembly / "review.json"
    sealed = json.loads(seal_path.read_text())
    validate_review_access(sealed, agent_runtime_arn, agent_caller_role_arns)
    if not re.fullmatch(r"[0-9a-f]{40}", sealed.get("source_revision", "")):
        raise ValueError("Application source revision missing from sealed assembly")
    if sealed.get("account") != account or sealed.get("region") != "us-east-1":
        raise ValueError("Sealed application target mismatch")
    if any(
        sealed.get("files", {}).get(name) != value for name, value in inventory["templates"].items()
    ):
        raise ValueError("Application templates changed since assembly sealing")
    return {
        "template": template,
        "inputs": {
            "standard.yml": standard_path,
            "schemas.zip": archive,
            "assembly-review.json": seal_path,
        },
        "review": {
            "ready_to_apply": False,
            "implementation_complete": True,
            "application_boundary_arn": boundary_arn,
            "application_role_path": role_path(boundary_arn),
            "policy_notes": build_platform_policies(
                account, boundary_arn, agent_runtime_arn, agent_caller_role_arns
            )["review_notes"],
            **(
                {
                    "agent_runtime_arn": agent_runtime_arn,
                    "agent_caller_role_arns": agent_caller_role_arns,
                }
                if agent_runtime_arn is not None
                else {}
            ),
            "source_revision": sealed["source_revision"],
            "account": account,
            "region": "us-east-1",
            "assembly_review_sha256": sha256(seal_path),
            "cli_version": CLI_VERSION,
            "standard_sha256": sha256(standard_path),
            "schema_archive_sha256": sha256(archive),
            **inventory,
            "blocking_reviews": [
                "Review generated scoped policy candidates and declared global creation/discovery exceptions",
                "Deploy role direct DeleteStack is denied; change-set updates may still remove resources",
                "Verify the exact application boundary ARN is present on every generated application/helper role",
                "Review provider dependencies and exceptions for metadata/custom resource service tokens",
                "Validate generated template and final IAM policy with AWS under the human SSO identity",
                "Confirm the dedicated application_role_path is empty before initial bootstrap; refuse conflicting/unbounded roles",
                "Review retained bootstrap ECR/assets/KMS resources and their cleanup/cost ownership",
                "Approve the exact boundary-bearing application assembly and bootstrap candidate hashes",
            ],
        },
    }


def deployment_caller_policy(account: str) -> dict:
    return {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": ["sts:AssumeRole", "sts:TagSession"],
                "Resource": [
                    f"arn:aws:iam::{account}:role/cdk-hnb659fds-deploy-role-{account}-us-east-1",
                    f"arn:aws:iam::{account}:role/cdk-hnb659fds-file-publishing-role-{account}-us-east-1",
                ],
            },
            {
                "Effect": "Allow",
                "Action": [
                    "cloudformation:DescribeStacks",
                    "cloudformation:DescribeStackEvents",
                    "cloudformation:ListStackResources",
                ],
                "Resource": [
                    f"arn:aws:cloudformation:us-east-1:{account}:stack/{name}/*"
                    for name in (*STORAGE, "CDKToolkit")
                ],
            },
            {
                "Effect": "Allow",
                "Action": ["ssm:GetParameter"],
                "Resource": f"arn:aws:ssm:us-east-1:{account}:parameter/cdk-bootstrap/hnb659fds/version",
            },
        ],
    }


def validation_script(account: str, path: str) -> str:
    """Operator-run AWS reads only; no bootstrap/apply command or approval toggle."""
    return r"""param([string]$Profile = "ambient-sandbox", [string]$Region = "us-east-1")
$ErrorActionPreference = 'Stop'
if ($Region -ne 'us-east-1') { throw 'Unexpected region' }
$review = Get-Content -Raw (Join-Path $PSScriptRoot 'execution-permissions.review.json') | ConvertFrom-Json
$names = @($review.validation_files.PSObject.Properties.Name)
if ($review.implementation_complete -ne $true -or $names.Count -eq 0) { throw 'Incomplete review packet' }
foreach ($required in @('application-boundary.json', 'deployment-caller-policy.json', 'bootstrap-template.json', 'validate-bootstrap.ps1')) {
  if ($names -notcontains $required) { throw 'Required validation file missing from manifest' }
}
$count = @($names | Where-Object { $_ -match '^execution-policy-[0-9]+\.json$' }).Count
if ($count -lt 1 -or $count -gt 10) { throw 'Invalid execution policy inventory' }
foreach ($entry in $review.validation_files.PSObject.Properties) {
  $hash = (Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $PSScriptRoot $entry.Name)).Hash.ToLower()
  if ($hash -ne $entry.Value) { throw 'Review packet hash mismatch' }
}
$identityRaw = & aws sts get-caller-identity --profile $Profile --output json
if ($LASTEXITCODE -ne 0) { throw 'Identity read failed' }
if (($identityRaw | ConvertFrom-Json).Account -ne '__ACCOUNT__') { throw 'Wrong account' }
$rolesRaw = & aws iam list-roles --path-prefix '__PATH__' --profile $Profile --output json
if ($LASTEXITCODE -ne 0) { throw 'Role namespace inventory failed' }
$roleResult = $rolesRaw | ConvertFrom-Json
if ($roleResult.IsTruncated) { throw 'Incomplete IAM namespace inventory' }
if (@($roleResult.Roles).Count -ne 0) { throw 'Reserved application role namespace is not empty; stop commissioning' }
$findings = @()
$files = @($review.validation_files.PSObject.Properties.Name | Where-Object { $_ -in @('application-boundary.json', 'deployment-caller-policy.json') -or $_ -match '^execution-policy-[0-9]+\.json$' })
foreach ($name in $files) {
  $file = 'file://' + ((Join-Path $PSScriptRoot $name) -replace '\\', '/')
  $raw = & aws accessanalyzer validate-policy --policy-document $file --policy-type IDENTITY_POLICY --region $Region --profile $Profile --output json
  if ($LASTEXITCODE -ne 0) { throw 'IAM validation API failed' }
  $result = $raw | ConvertFrom-Json
  if ($result.PSObject.Properties.Name -notcontains 'findings' -or $null -eq $result.findings) { throw 'Malformed IAM validation response' }
  if ($result.nextToken) { throw 'Incomplete policy validation findings; obtain remaining pages' }
  foreach ($finding in @($result.findings)) {
    $findings += [pscustomobject]@{ policy = $name; finding = $finding }
  }
}
$template = 'file://' + ((Join-Path $PSScriptRoot 'bootstrap-template.json') -replace '\\', '/')
$templateRaw = & aws cloudformation validate-template --template-body $template --region $Region --profile $Profile --output json
if ($LASTEXITCODE -ne 0) { throw 'CloudFormation template validation failed' }
$templateResult = $templateRaw | ConvertFrom-Json
if ($templateResult.Capabilities -notcontains 'CAPABILITY_NAMED_IAM') { throw 'Expected named-IAM capabilities missing from template validation' }
$blocking = @($findings | Where-Object { $_.finding.findingType -in @('ERROR', 'SECURITY_WARNING') })
[pscustomobject]@{ account = '__ACCOUNT__'; namespace_empty = $true; template_validated = $true; capabilities = $templateResult.Capabilities; findings = $findings; approved = $false } | ConvertTo-Json -Depth 30 | Set-Content -Encoding utf8 (Join-Path $PSScriptRoot 'aws-validation-result.json')
if ($blocking.Count -ne 0) { throw 'Policy findings require correction or explicit review; see aws-validation-result.json' }
Write-Output 'Read-only AWS validation completed. Human review and bootstrap approval remain required.'
""".replace("__ACCOUNT__", account).replace("__PATH__", path)


def write_packet(result: dict, output: Path, account: str) -> None:
    if output.exists() and any(output.iterdir()):
        raise ValueError("Use a fresh bootstrap review output directory")
    output.mkdir(parents=True, exist_ok=True)
    template = result["template"]
    review = result["review"]
    (output / "bootstrap-template.review.yml").write_text(yaml.safe_dump(template, sort_keys=False))
    compact = json.dumps(template, separators=(",", ":"))
    if len(compact.encode()) > 51200:
        raise ValueError("Review template exceeds direct CloudFormation validation limit")
    (output / "bootstrap-template.json").write_text(compact)
    resources = template["Resources"]
    files = ["bootstrap-template.review.yml", "bootstrap-template.json"]
    for name, source in result.get("inputs", {}).items():
        target = output / "inputs" / name
        target.parent.mkdir(exist_ok=True)
        shutil.copyfile(source, target)
        key = {
            "standard.yml": "standard_sha256",
            "schemas.zip": "schema_archive_sha256",
            "assembly-review.json": "assembly_review_sha256",
        }[name]
        expected = review[key]
        if sha256(target) != expected:
            raise ValueError("Bootstrap review input changed during generation")
        files.append(f"inputs/{name}")
    documents = {
        "deployment-caller-policy.json": deployment_caller_policy(account),
        "application-boundary.json": resources["SandboxApplicationBoundary"]["Properties"][
            "PolicyDocument"
        ],
    }
    for name, resource in resources.items():
        if name.startswith("SandboxExecutionPolicy"):
            documents[f"execution-policy-{name.removeprefix('SandboxExecutionPolicy')}.json"] = (
                resource["Properties"]["PolicyDocument"]
            )
    for name, document in documents.items():
        (output / name).write_text(json.dumps(document, indent=2) + "\n")
        files.append(name)
    (output / "validate-bootstrap.ps1").write_text(
        validation_script(account, review["application_role_path"])
    )
    files.append("validate-bootstrap.ps1")
    review["validation_files"] = {name: sha256(output / name) for name in files}
    (output / "execution-permissions.review.json").write_text(json.dumps(review, indent=2) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assembly", type=Path, required=True)
    parser.add_argument("--standard-template", type=Path, required=True)
    parser.add_argument("--schemas", type=Path, required=True)
    parser.add_argument("--account", required=True)
    parser.add_argument("--caller-arn", action="append", required=True)
    parser.add_argument("--boundary-arn", required=True)
    parser.add_argument("--agent-runtime-arn")
    parser.add_argument("--chat-execution-role-arn")
    parser.add_argument("--job-execution-role-arn")
    parser.add_argument("--output", type=Path, default=Path("dist/bootstrap-review"))
    args = parser.parse_args()
    result = packet(
        args.assembly,
        args.standard_template,
        args.schemas,
        args.account,
        args.caller_arn,
        args.boundary_arn,
        args.agent_runtime_arn,
        {
            "chat_execution": args.chat_execution_role_arn,
            "job_execution": args.job_execution_role_arn,
        }
        if args.chat_execution_role_arn is not None or args.job_execution_role_arn is not None
        else None,
    )
    write_packet(result, args.output, args.account)
    print(
        "Bootstrap template SHA256:",
        result["review"]["validation_files"]["bootstrap-template.json"],
    )
    print("Review packet generated; ready_to_apply=false. No AWS API called.")


if __name__ == "__main__":
    main()
