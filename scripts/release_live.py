"""Read-only stack identity, AgentCore and application trigger verification."""

import json
import re
from pathlib import Path

from scripts.release_authorization import (
    apply_authorization_delta,
    capture_authorization,
    compare_authorization,
    normalized,
    pages,
    validate_authorization,
)

COMPLETE = {"CREATE_COMPLETE", "UPDATE_COMPLETE"}


def read(directory: Path, name: str) -> dict:
    path = directory.resolve()
    if not isinstance(name, str) or Path(name).is_absolute() or ".." in Path(name).parts:
        raise ValueError("Unsafe live verification input")
    for part in Path(name).parts:
        path /= part
        if path.is_symlink():
            raise ValueError("Verification inputs must not use symlinks")
    return json.loads(path.read_text())


def physical_resources(cfn, stack_id: str) -> list:
    return [
        {
            "logical_id": r["LogicalResourceId"],
            "physical_id": r["PhysicalResourceId"],
            "type": r["ResourceType"],
        }
        for r in pages(
            cfn,
            "list_stack_resources",
            "StackResourceSummaries",
            token="NextToken",
            more="NextToken",
            StackName=stack_id,
        )
        if r.get("ResourceStatus") != "DELETE_COMPLETE"
    ]


def stable_stack(cfn, stack_id: str) -> dict:
    values = cfn.describe_stacks(StackName=stack_id)["Stacks"]
    if (
        len(values) != 1
        or values[0]["StackId"] != stack_id
        or values[0]["StackStatus"] not in COMPLETE
    ):
        raise ValueError("Live stack identity or readiness changed")
    return values[0]


def routine_entries(packet, plan):
    if "ambient-release-commissioning" not in packet["snapshots"]:
        raise ValueError("Administrator-owned authorization snapshot required")
    entries = {e["stack_name"]: e for e in plan["change_sets"]}
    if set(entries) - {"ambient-agent-runtime", "amb-sandbox-MultiAgent"}:
        raise ValueError("Routine plan targets an administrator stack")
    return entries


def verify_authorization(directory, packet, plan, clients, completed: bool) -> dict:
    cfn = clients("cloudformation")
    expected = {"roles": {}, "policies": {}}
    resources = []
    deltas = []
    entries = routine_entries(packet, plan)
    verify_executor_snapshot(directory, packet)
    for name, snapshot in packet["snapshots"].items():
        stable_stack(cfn, snapshot["stack_id"])
        live = physical_resources(cfn, snapshot["stack_id"])
        if sorted(live, key=lambda r: r["logical_id"]) != sorted(
            snapshot["resources"], key=lambda r: r["logical_id"]
        ):
            raise ValueError("Reviewed physical resource identities changed")
        resources.extend(live)
        saved = read(directory, snapshot["authorization"])
        validate_authorization(saved, packet["account"])
        for kind in ("roles", "policies"):
            for key, value in saved[kind].items():
                if key in expected[kind] and expected[kind][key] != value:
                    raise ValueError("Prepared authorization snapshots disagree")
                expected[kind][key] = value
        old = read(directory, snapshot["template"])
        current = cfn.get_template(StackName=snapshot["stack_id"], TemplateStage="Original")[
            "TemplateBody"
        ]
        current = json.loads(current) if isinstance(current, str) else current
        desired = read(directory, entries[name]["template"]) if name in entries else old
        if current != (desired if completed else old):
            if completed or current != desired:
                raise ValueError("Live template is outside the approved transition")
        if current != old:
            validate_transition(name, old, desired, packet)
            deltas.append((old, desired, live))
    for old, desired, live in deltas:
        apply_authorization_delta(expected, old, desired, live, caller_names(packet))
    actual = capture_authorization(clients, resources, packet["account"])
    compare_authorization(actual, expected)
    return {"roles_verified": len(actual["roles"]), "policies_verified": len(actual["policies"])}


def verify_executor_snapshot(directory, packet):
    from infrastructure.release_permissions import executor_policy_documents

    snapshot = packet["snapshots"]["CDKToolkit"]
    saved = read(directory, snapshot["authorization"])
    config = packet["config"]
    arn = f"arn:aws:iam::{packet['account']}:role/cdk-hnb659fds-cfn-exec-role-{packet['account']}-{packet['region']}"
    if config["execution_role_arn"] != arn:
        raise ValueError("CloudFormation executor identity differs from the frozen bootstrap")
    documents = executor_policy_documents(packet["account"], config["application_boundary_arn"])
    role = saved["roles"].get(arn)
    trust = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": "sts:AssumeRole",
                "Principal": {"Service": "cloudformation.amazonaws.com"},
            }
        ],
    }
    if (
        not role
        or role["boundary"] is not None
        or role["inline"]
        or set(role["attached"]) != set(documents)
        or normalized(role["trust"]) != normalized(trust)
    ):
        raise ValueError("CloudFormation executor authority differs from its reviewed source")
    for policy_arn, expected in documents.items():
        if normalized(saved["policies"].get(policy_arn, {}).get("document")) != normalized(
            expected
        ):
            raise ValueError("CloudFormation executor permission ceilings differ from source")


def preflight(directory: Path, packet: dict, plan: dict, clients) -> dict:
    result = verify_authorization(directory, packet, plan, clients, False)
    result.update(application_controls(directory, packet, plan, clients, False))
    if "ambient-agent-runtime" in packet["snapshots"]:
        baseline = {
            **plan,
            "change_sets": [
                e for e in plan["change_sets"] if e["stack_name"] != "ambient-agent-runtime"
            ],
        }
        candidates = [e for e in plan["change_sets"] if e["stack_name"] == "ambient-agent-runtime"]
        if candidates:
            current = clients("cloudformation").get_template(
                StackName=candidates[0]["stack_id"], TemplateStage="Original"
            )["TemplateBody"]
            current = json.loads(current) if isinstance(current, str) else current
            if current == read(directory, candidates[0]["template"]):
                baseline = plan
        result.update(runtime_state(directory, packet, baseline, clients))
    return result


def runtime_state(directory, packet, plan, clients) -> dict:
    entries = [e for e in plan["change_sets"] if e["stack_name"] == "ambient-agent-runtime"]
    snapshot = packet["snapshots"].get("ambient-agent-runtime")
    entry = entries[0] if entries else snapshot
    if entry is None:
        return {}
    cfn = clients("cloudformation")
    stack = stable_stack(cfn, entry["stack_id"])
    outputs = {v["OutputKey"]: v["OutputValue"] for v in stack["Outputs"]}
    template = read(directory, entry["template"])
    resources = physical_resources(cfn, entry["stack_id"])
    actual_template = cfn.get_template(StackName=entry["stack_id"], TemplateStage="Original")[
        "TemplateBody"
    ]
    actual_template = (
        json.loads(actual_template) if isinstance(actual_template, str) else actual_template
    )
    if actual_template != template or {r["logical_id"] for r in resources} != set(
        template["Resources"]
    ):
        raise ValueError("Runtime stack differs from its approved template")
    if [r["Type"] for r in template["Resources"].values()] != ["AWS::BedrockAgentCore::Runtime"]:
        raise ValueError("Runtime stack may not own IAM resources")
    props = next(
        r["Properties"]
        for r in template["Resources"].values()
        if r["Type"] == "AWS::BedrockAgentCore::Runtime"
    )
    from scripts.release_settings import runtime_output_arn

    arn, runtime_id = (
        runtime_output_arn(outputs, packet["account"], packet["region"]),
        outputs["AgentRuntimeId"],
    )
    if (
        arn
        != f"arn:aws:bedrock-agentcore:{packet['region']}:{packet['account']}:runtime/{runtime_id}"
        or not runtime_id.startswith(packet["config"]["runtime_name"] + "-")
    ):
        raise ValueError("Runtime output identity differs from the approved target")
    control = clients("bedrock-agentcore-control")
    live = control.get_agent_runtime(agentRuntimeId=runtime_id)
    endpoint = control.get_agent_runtime_endpoint(agentRuntimeId=runtime_id, endpointName="DEFAULT")
    version = live.get("agentRuntimeVersion")
    code = props["AgentRuntimeArtifact"]["CodeConfiguration"]
    source = code["Code"]["S3"]
    expected = {
        "agentRuntimeArn": arn,
        "agentRuntimeId": runtime_id,
        "agentRuntimeName": props["AgentRuntimeName"],
        "roleArn": outputs["RuntimeRoleArn"],
        "status": "READY",
        "environmentVariables": props["EnvironmentVariables"],
        "protocolConfiguration": {"serverProtocol": props["ProtocolConfiguration"]},
        "metadataConfiguration": {"requireMMDSV2": True},
        "networkConfiguration": {"networkMode": "PUBLIC"},
        "platformVersion": "V1",
        "lifecycleConfiguration": {
            "idleRuntimeSessionTimeout": props["LifecycleConfiguration"][
                "IdleRuntimeSessionTimeout"
            ],
            "maxLifetime": props["LifecycleConfiguration"]["MaxLifetime"],
        },
        "agentRuntimeArtifact": {
            "codeConfiguration": {
                "code": {
                    "s3": {
                        "bucket": source["Bucket"],
                        "prefix": source["Prefix"],
                        "versionId": source["VersionId"],
                    }
                },
                "runtime": code["Runtime"],
                "entryPoint": code["EntryPoint"],
            }
        },
    }
    if (
        any(
            live.get(k)
            for k in (
                "authorizerConfiguration",
                "requestHeaderConfiguration",
                "filesystemConfigurations",
                "capacityProviderConfiguration",
            )
        )
        or any(live.get(k) != v for k, v in expected.items())
        or not isinstance(version, str)
        or not re.fullmatch(r"[1-9][0-9]*", version)
        or any(
            endpoint.get(k) != v
            for k, v in {
                "agentRuntimeArn": arn,
                "name": "DEFAULT",
                "status": "READY",
                "liveVersion": version,
                "agentRuntimeEndpointArn": arn + "/runtime-endpoint/DEFAULT",
            }.items()
        )
        or endpoint.get("targetVersion") not in (None, version)
    ):
        raise ValueError("Runtime configuration or DEFAULT endpoint differs from the release")
    verify_external_runtime_role(directory, packet, clients, outputs, props)
    return {"runtime_arn": arn, "runtime_version": version, "default_ready": True}


def validate_transition(name, old, desired, packet):
    if name == "amb-sandbox-MultiAgent":
        validate_application_iam(old, desired, packet)
    elif name != "ambient-agent-runtime" or any(
        r["Type"].startswith("AWS::IAM::") for r in desired["Resources"].values()
    ):
        raise ValueError("Routine release cannot change administrator IAM")


def caller_names(packet):
    return {arn.rsplit("/", 1)[-1] for arn in packet["runtime"].get("callers", {}).values()}


def validate_application_iam(old, new, packet):
    snapshot = packet["snapshots"]["amb-sandbox-MultiAgent"]
    allowed = caller_names(packet)
    physical = {r["logical_id"]: r["physical_id"] for r in snapshot["resources"]}
    for logical, item in new["Resources"].items():
        before = old["Resources"].get(logical)
        if not item["Type"].startswith("AWS::IAM::") or item == before:
            continue
        if before is None or item["Type"] != before["Type"]:
            raise ValueError("Routine releases cannot add IAM resources")
        a, b = before["Properties"], item["Properties"]
        if item["Type"] == "AWS::IAM::Role":
            if physical[logical] not in allowed or {
                k: v for k, v in a.items() if k != "Policies"
            } != {k: v for k, v in b.items() if k != "Policies"}:
                raise ValueError("Routine release cannot change role identity or ceiling")
        elif item["Type"] == "AWS::IAM::Policy":
            if (
                {k: v for k, v in a.items() if k != "PolicyDocument"}
                != {k: v for k, v in b.items() if k != "PolicyDocument"}
                or not b.get("Roles")
                or any(physical[r["Ref"]] not in allowed for r in b["Roles"])
            ):
                raise ValueError("Inline policy change is outside frozen application callers")
        else:
            raise ValueError("Routine release cannot change managed permission ceilings")


def verify_external_runtime_role(directory, packet, clients, outputs, props):
    from infrastructure.runtime_access import runtime_boundary_arn, runtime_role_arn

    arn = runtime_role_arn(packet["account"], packet["config"]["runtime_name"])
    boundary = runtime_boundary_arn(packet["account"], packet["config"]["runtime_name"])
    snapshot = packet["snapshots"]["ambient-release-commissioning"]
    saved = read(directory, snapshot["authorization"])
    role = saved["roles"].get(arn)
    if (
        outputs["RuntimeRoleArn"] != arn
        or props["RoleArn"] != arn
        or not role
        or role["boundary"] != boundary
    ):
        raise ValueError("Runtime does not use its administrator-owned role and boundary")
    selected = [
        r for r in snapshot["resources"] if r["physical_id"] in {arn.rsplit("/", 1)[-1], boundary}
    ]
    actual = capture_authorization(clients, selected, packet["account"])
    compare_authorization(
        actual,
        {
            "roles": {arn: role},
            "policies": {key: saved["policies"][key] for key in {boundary, *role["attached"]}},
        },
    )


def application_controls(directory, packet, plan, clients, completed: bool) -> dict:
    snapshot = packet["snapshots"]["amb-sandbox-MultiAgent"]
    cfn = clients("cloudformation")
    stable_stack(cfn, snapshot["stack_id"])
    template = cfn.get_template(StackName=snapshot["stack_id"], TemplateStage="Original")[
        "TemplateBody"
    ]
    template = json.loads(template) if isinstance(template, str) else template
    resources = template["Resources"]
    physical = {r["logical_id"]: r["physical_id"] for r in snapshot["resources"]}
    functions = application_functions(packet, clients, resources, physical, snapshot)
    mappings = [
        r["Properties"]
        for r in resources.values()
        if r["Type"] == "AWS::Lambda::EventSourceMapping"
    ]
    actual = list(
        pages(
            clients("lambda"),
            "list_event_source_mappings",
            "EventSourceMappings",
            more="NextMarker",
            FunctionName="amb-sandbox-job-execution",
        )
    )
    if len(mappings) != 1 or len(actual) != 1:
        raise ValueError("Unexpected live event mapping inventory")
    mapping, live = mappings[0], actual[0]
    queue = physical[mapping["EventSourceArn"]["Fn::GetAtt"][0]].rsplit("/", 1)[-1]
    expected = {
        "FunctionArn": functions["amb-sandbox-job-execution"],
        "EventSourceArn": f"arn:aws:sqs:{packet['region']}:{packet['account']}:{queue}",
        "State": "Enabled" if mapping.get("Enabled", True) else "Disabled",
        "ScalingConfig": mapping.get("ScalingConfig", {}),
    }
    if any(live.get(k, {} if k == "ScalingConfig" else None) != v for k, v in expected.items()):
        raise ValueError("Live worker mapping differs from the approved controls")
    schedules = [
        (k, r["Properties"])
        for k, r in resources.items()
        if r["Type"] == "AWS::Events::Rule" and "ScheduleExpression" in r["Properties"]
    ]
    if len(schedules) != 1:
        raise ValueError("Expected one scheduler")
    logical, desired = schedules[0]
    rule = clients("events").describe_rule(Name=physical[logical])
    targets = list(
        pages(
            clients("events"),
            "list_targets_by_rule",
            "Targets",
            token="NextToken",
            more="NextToken",
            Rule=physical[logical],
        )
    )
    if (
        rule.get("State") != desired["State"]
        or rule.get("ScheduleExpression") != desired["ScheduleExpression"]
        or len(targets) != 1
        or targets[0].get("Arn") != functions["amb-sandbox-scheduler"]
        or set(targets[0]) - {"Arn", "Id"}
        or targets[0].get("Id") != desired["Targets"][0]["Id"]
    ):
        raise ValueError("Live scheduler differs from the approved controls")
    return {"application_controls_verified": True}


def verify(directory: Path, packet: dict, plan: dict, clients) -> dict:
    result = verify_authorization(directory, packet, plan, clients, True)
    result.update(runtime_state(directory, packet, plan, clients))
    result.update(application_controls(directory, packet, plan, clients, True))
    return result


def application_functions(packet, clients, resources, physical, snapshot):
    functions = {}
    for logical, item in resources.items():
        if item["Type"] != "AWS::Lambda::Function":
            continue
        props = item["Properties"]
        if props.get("FunctionName") not in {
            "amb-sandbox-chat-execution",
            "amb-sandbox-job-execution",
            "amb-sandbox-scheduler",
        }:
            continue
        name = physical[logical]
        live = clients("lambda").get_function_configuration(FunctionName=name)
        role_name = physical[props["Role"]["Fn::GetAtt"][0]]
        role_arn = next(arn for arn in snapshot["role_ids"] if arn.rsplit("/", 1)[-1] == role_name)
        arn = f"arn:aws:lambda:{packet['region']}:{packet['account']}:function:{name}"
        if (
            live.get("FunctionArn") != arn
            or live.get("Role") != role_arn
            or live.get("Handler") != props["Handler"]
            or live.get("Runtime") != props["Runtime"]
            or live.get("State") != "Active"
            or live.get("LastUpdateStatus") != "Successful"
        ):
            raise ValueError("Live application function binding changed")
        capacity = clients("lambda").get_function_concurrency(FunctionName=name)
        if ("ReservedConcurrentExecutions" in capacity) != (
            "ReservedConcurrentExecutions" in props
        ) or capacity.get("ReservedConcurrentExecutions") != props.get(
            "ReservedConcurrentExecutions"
        ):
            raise ValueError("Live application concurrency changed")
        functions[name] = arn
    if len(functions) != 3:
        raise ValueError("Expected three application execution controls")
    return functions
