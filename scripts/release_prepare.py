"""Read live identities and build credential-isolated inputs for release packets."""

import base64
import copy
import json
import os
import sys
import tempfile
from pathlib import Path

from infrastructure.agent_access import build_platform_policies, validate_agent_access
from scripts.release_packet import (
    ROOT,
    RUNTIME_STACK,
    STACKS,
    artifact,
    canonical,
    unlinked,
)
from scripts.release_settings import (
    ADMIN_STACK,
    admin_review,
    check_admin_snapshot,
    discover_encryption,
    runtime_settings,
    verify_object_encryption,
)
from scripts.review_agent_features import seal_operational
from scripts.sandbox_assembly import CDK_VERSION
from scripts.sandbox_delivery import offline_run


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical(value))


def snapshot(directory: Path, name: str, config: dict, clients, optional=False) -> dict | None:
    cfn = clients("cloudformation")
    try:
        stack = cfn.describe_stacks(StackName=name)["Stacks"][0]
    except Exception as error:
        detail = getattr(error, "response", {}).get("Error", {})
        if (
            optional
            and detail.get("Code") == "ValidationError"
            and "does not exist" in detail.get("Message", "")
        ):
            return None
        raise
    if stack["StackStatus"] not in {"CREATE_COMPLETE", "UPDATE_COMPLETE"}:
        raise ValueError("Existing stack is not stable for release preparation")
    if not stack["StackId"].startswith(
        f"arn:aws:cloudformation:us-east-1:{config['account']}:stack/{name}/"
    ):
        raise ValueError("Existing stack target mismatch")
    template = cfn.get_template(StackName=stack["StackId"], TemplateStage="Original")[
        "TemplateBody"
    ]
    template = json.loads(template) if isinstance(template, str) else template
    relative = f"inputs/snapshots/{name}.json"
    write_json(directory / relative, template)
    resources = []
    role_ids = {}
    for page in cfn.get_paginator("list_stack_resources").paginate(StackName=stack["StackId"]):
        for value in page["StackResourceSummaries"]:
            if value.get("ResourceStatus") == "DELETE_COMPLETE":
                continue
            item = {
                "logical_id": value["LogicalResourceId"],
                "physical_id": value["PhysicalResourceId"],
                "type": value["ResourceType"],
            }
            resources.append(item)
            if item["type"] in {"AWS::IAM::Role", "AWS::IAM::ServiceLinkedRole"}:
                role = clients("iam").get_role(RoleName=item["physical_id"])["Role"]
                role_ids[role["Arn"]] = role["RoleId"]
    return {
        "stack_id": stack["StackId"],
        "template": relative,
        "parameters": stack.get("Parameters", []),
        "role_arn": stack.get("RoleARN"),
        "resources": resources,
        "role_ids": role_ids,
        "outputs": {v["OutputKey"]: v["OutputValue"] for v in stack.get("Outputs", [])},
        "authorization": write_authorization(directory, name, resources, config, clients),
    }


def write_authorization(directory: Path, name: str, resources: list, config: dict, clients) -> str:
    from scripts.release_live import capture_authorization

    relative = f"inputs/snapshots/{name}-authorization.json"
    write_json(directory / relative, capture_authorization(clients, resources, config["account"]))
    return relative


def identity_service_role(clients) -> bool:
    try:
        clients("iam").get_role(RoleName="AWSServiceRoleForBedrockAgentCoreRuntimeIdentity")
        return True
    except Exception as error:
        if getattr(error, "response", {}).get("Error", {}).get("Code") == "NoSuchEntity":
            raise ValueError(
                "Admin runtime identity service role must be commissioned first"
            ) from error
        raise


def snapshots(directory: Path, config: dict, stage: str, clients) -> dict:
    result = {name: snapshot(directory, name, config, clients) for name in (*STACKS, ADMIN_STACK)}
    runtime = snapshot(directory, RUNTIME_STACK, config, clients, optional=stage == "runtime")
    if runtime is not None:
        result[RUNTIME_STACK] = runtime
    return result


def prepare_runtime_package(directory, revision, config, snapshots, clients) -> dict:
    result = runtime_package(directory, revision, config, snapshots)
    result["code_encryption"] = discover_encryption(result["code_bucket"], config, clients)
    result["settings"] = runtime_settings(config, result)
    check_admin_snapshot(directory, {"config": config, "runtime": result, "snapshots": snapshots})
    return result


def runtime_package(directory: Path, revision: str, config: dict, snapshots: dict) -> dict:
    from agent.build_runtime import build_runtime

    bucket = next(
        v["physical_id"]
        for v in snapshots["CDKToolkit"]["resources"]
        if v["logical_id"] == "StagingBucket" and v["type"] == "AWS::S3::Bucket"
    )
    signal = snapshots["amb-sandbox-MultiAgent"]["outputs"]["SignalUploadsBucketName"]
    output = directory / "inputs/runtime-package"
    review = build_runtime(
        ROOT,
        output,
        config["model_id"],
        f"arn:aws:bedrock:us-east-1:{config['account']}:guardrail/{config['guardrail_id']}",
        config["guardrail_version"],
    )
    if review["source_revision"] != revision:
        raise ValueError("Runtime source moved during preparation")
    result = {
        "package": "inputs/runtime-package/runtime.zip",
        "review": "inputs/runtime-package/review.json",
        "zip_sha256": review["zip_sha256"],
        "code_bucket": bucket,
        "code_key": f"operational-runtime/{review['zip_sha256']}.zip",
        "signal_bucket": signal,
    }
    return result


def caller_roles(config: dict, platform: dict, clients) -> tuple[dict, dict]:
    callers, ids = {}, {}
    for kind, function in (
        ("chat_execution", "amb-sandbox-chat-execution"),
        ("job_execution", "amb-sandbox-job-execution"),
    ):
        resources = [
            r
            for r in platform["resources"]
            if r["type"] == "AWS::Lambda::Function" and r["physical_id"] == function
        ]
        if len(resources) != 1:
            raise ValueError("Existing operational function binding is missing")
        current = clients("lambda").get_function_configuration(FunctionName=function)
        arn = current["Role"]
        role = clients("iam").get_role(RoleName=arn.rsplit("/", 1)[-1])["Role"]
        if (
            role["Arn"] != arn
            or platform["role_ids"].get(arn) != role["RoleId"]
            or role.get("PermissionsBoundary", {}).get("PermissionsBoundaryArn")
            != config["application_boundary_arn"]
        ):
            raise ValueError("Existing caller role is not the reviewed stack-owned identity")
        callers[kind], ids[kind] = arn, role["RoleId"]
    return callers, ids


def ready_runtime(config: dict, packet: dict, clients) -> dict:
    from infrastructure.runtime_access import runtime_role_arn
    from scripts.release_settings import runtime_output_arn

    snapshot = packet["snapshots"][RUNTIME_STACK]
    arn = runtime_output_arn(snapshot["outputs"], config["account"], config["region"])
    runtime_id = arn.rsplit("/", 1)[-1]
    current = clients("bedrock-agentcore-control").get_agent_runtime(agentRuntimeId=runtime_id)
    endpoint = clients("bedrock-agentcore-control").get_agent_runtime_endpoint(
        agentRuntimeId=runtime_id, endpointName="DEFAULT"
    )
    if (
        current.get("roleArn") != runtime_role_arn(config["account"], config["runtime_name"])
        or current.get("status") != "READY"
        or current.get("metadataConfiguration") != {"requireMMDSV2": True}
        or current.get("platformVersion") != "V1"
        or endpoint.get("status") != "READY"
        or endpoint.get("name") != "DEFAULT"
        or endpoint.get("agentRuntimeArn") != arn
        or endpoint.get("agentRuntimeEndpointArn") != arn + "/runtime-endpoint/DEFAULT"
        or current.get("agentRuntimeArn") != arn
        or current.get("agentRuntimeName") != config["runtime_name"]
        or endpoint.get("liveVersion") != current.get("agentRuntimeVersion")
        or endpoint.get("targetVersion") not in (None, current.get("agentRuntimeVersion"))
    ):
        raise ValueError("Selected runtime and DEFAULT endpoint must be READY")
    callers, role_ids = caller_roles(config, packet["snapshots"]["amb-sandbox-MultiAgent"], clients)
    validate_agent_access(config["account"], config["application_boundary_arn"], arn, callers)
    return {
        "arn": arn,
        "runtime_id": runtime_id,
        "runtime_stack_id": snapshot["stack_id"],
        "callers": callers,
        "caller_role_ids": role_ids,
        "observed": {
            key: current.get(key)
            for key in (
                "agentRuntimeArn",
                "agentRuntimeName",
                "agentRuntimeVersion",
                "roleArn",
                "status",
                "agentRuntimeArtifact",
                "metadataConfiguration",
                "platformVersion",
            )
        },
    }


def check_runtime_code(directory: Path, config: dict, packet: dict, clients) -> None:
    runtime = packet["runtime"]
    template = json.loads(
        artifact(directory, packet["snapshots"][RUNTIME_STACK]["template"]).read_text()
    )
    resources = [
        r for r in template["Resources"].values() if r["Type"] == "AWS::BedrockAgentCore::Runtime"
    ]
    if len(resources) != 1:
        raise ValueError("Expected one owned runtime resource")
    code = resources[0]["Properties"]["AgentRuntimeArtifact"]["CodeConfiguration"]
    observed = runtime["observed"]["agentRuntimeArtifact"]["codeConfiguration"]
    source = code["Code"]["S3"]
    if code["Runtime"] != "PYTHON_3_13" or code["EntryPoint"] != ["app.py"]:
        raise ValueError("Runtime configuration differs from the package")
    if observed != {
        "code": {
            "s3": {
                "bucket": source["Bucket"],
                "prefix": source["Prefix"],
                "versionId": source["VersionId"],
            }
        },
        "runtime": "PYTHON_3_13",
        "entryPoint": ["app.py"],
    }:
        raise ValueError("Live runtime artifact differs from its stack")
    if (
        source["Bucket"] != runtime["code_bucket"]
        or source["Prefix"] != runtime["code_key"]
        or not isinstance(source["VersionId"], str)
        or source["VersionId"] in ("", "null")
    ):
        raise ValueError("Live runtime code is not the newly reviewed content-addressed package")
    head = clients("s3").head_object(
        Bucket=source["Bucket"],
        Key=source["Prefix"],
        VersionId=source["VersionId"],
        ChecksumMode="ENABLED",
        ExpectedBucketOwner=config["account"],
    )
    verify_object_encryption(head, runtime["code_encryption"])
    checksum = base64.b64encode(bytes.fromhex(runtime["zip_sha256"])).decode()
    if (
        head.get("VersionId") != source["VersionId"]
        or head.get("ChecksumSHA256") != checksum
        or head.get("ContentLength") != artifact(directory, runtime["package"]).stat().st_size
    ):
        raise ValueError("Live runtime object checksum/version/size mismatch")
    runtime["code_version"] = source["VersionId"]
    runtime["code_checksum_sha256"] = checksum
    verify_runtime_template(directory, config, runtime, template)


def verify_runtime_template(directory: Path, config: dict, runtime: dict, live: dict) -> None:
    settings = {
        **runtime["settings"],
        "code_bucket": runtime["code_bucket"],
        "code_key": runtime["code_key"],
        "code_version": runtime["code_version"],
    }
    path = directory / "inputs/runtime-settings.json"
    write_json(path, settings)
    with tempfile.TemporaryDirectory(prefix="ambient-runtime-review-") as temporary:
        output = Path(temporary) / "assembly"
        offline_run(
            [
                sys.executable,
                "-m",
                "infrastructure.agent_runtime_stack",
                "--settings",
                str(path),
                "--output",
                str(output),
            ]
        )
        manifest = json.loads((output / "manifest.json").read_text())
        expected = json.loads(
            (
                output / manifest["artifacts"][RUNTIME_STACK]["properties"]["templateFile"]
            ).read_text()
        )
    if expected != live:
        raise ValueError("Runtime stack differs from the current scoped model/guardrail template")


def build_application(directory: Path, config: dict, runtime: dict) -> Path:
    path = ROOT / "infrastructure/config.yml"
    unlinked(path)
    if path.exists():
        raise ValueError("Refusing to overwrite local infrastructure configuration")
    values = {
        **config["application_config"],
        "enable_api_tracing": False,
        "disable_agent_execution": False,
        "enable_agent_features": True,
        "application_permissions_boundary_arn": config["application_boundary_arn"],
        "agent_runtime_arn": runtime["arn"],
        "agent_caller_role_arns": runtime["callers"],
    }
    assembly = directory / "inputs/assembly"
    path.write_bytes(canonical(values))
    try:
        for command in (
            ["npm", "--prefix", "frontend", "ci"],
            ["npm", "--prefix", "frontend", "audit", "--audit-level=moderate"],
            ["npm", "--prefix", "frontend", "run", "build"],
        ):
            offline_run(command)
        offline_run(
            [
                "npx",
                "--yes",
                f"aws-cdk@{CDK_VERSION}",
                "synth",
                "--no-lookups",
                "--output",
                str(assembly),
            ],
            env={
                **os.environ,
                "CDK_DEFAULT_ACCOUNT": config["account"],
                "CDK_DEFAULT_REGION": config["region"],
            },
        )
    finally:
        path.unlink()
    return assembly


def application(directory: Path, revision: str, config: dict, packet: dict, clients) -> None:
    runtime = packet["runtime"]
    runtime.update(ready_runtime(config, packet, clients))
    check_runtime_code(directory, config, packet, clients)
    assembly = build_application(directory, config, runtime)
    seal_operational(
        assembly,
        revision,
        config["account"],
        config["application_boundary_arn"],
        runtime["arn"],
        runtime["callers"],
        {
            "assumeRoleArn": config["deploy_role_arn"],
            "cloudFormationExecutionRoleArn": config["execution_role_arn"],
        },
    )
    base_name = "amb-sandbox.template.json"
    if json.loads((assembly / base_name).read_text()) != json.loads(
        artifact(directory, packet["snapshots"]["amb-sandbox"]["template"]).read_text()
    ):
        raise ValueError("Operational release cannot change the existing base stack")
    toolkit = json.loads(
        artifact(directory, packet["snapshots"]["CDKToolkit"]["template"]).read_text()
    )
    desired = copy.deepcopy(toolkit)
    desired["Resources"]["SandboxApplicationBoundary"]["Properties"]["PolicyDocument"] = (
        build_platform_policies(
            config["account"],
            config["application_boundary_arn"],
            runtime["arn"],
            runtime["callers"],
        )["application_boundary"]
    )
    write_json(directory / "inputs/templates/CDKToolkit.json", desired)
    write_json(directory / "inputs/admin-review.json", admin_review(packet, toolkit, desired))
    packet["templates"] = {
        "CDKToolkit": "inputs/templates/CDKToolkit.json",
        "amb-sandbox": "inputs/assembly/amb-sandbox.template.json",
        "amb-sandbox-MultiAgent": "inputs/assembly/amb-sandbox-MultiAgent.template.json",
    }
