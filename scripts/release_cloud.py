import hashlib
import json
import time
from pathlib import Path

from scripts import release_assets, release_change_rules, release_live, release_runtime
from scripts import release_changes as cf


def expected_template(directory: Path, entry: dict) -> dict:
    return json.loads(cf.safe_file(directory, entry["template"]).read_text())


def previous_template(directory: Path, packet: dict, name: str) -> dict | None:
    snapshot = packet["snapshots"].get(name)
    return (
        json.loads(cf.safe_file(directory, snapshot["template"]).read_text()) if snapshot else None
    )


def check_context(directory: Path, packet: dict, clients, exclude=()) -> None:
    cf.role_ids_match(clients, packet)
    for name, snapshot in packet["snapshots"].items():
        if name not in exclude:
            cf.snapshot_matches(directory, clients("cloudformation"), snapshot)


def activation_required(directory: Path, packet: dict) -> bool:
    name = "amb-sandbox-MultiAgent"
    old = previous_template(directory, packet, name)["Resources"]
    new = json.loads(cf.safe_file(directory, packet["templates"][name]).read_text())["Resources"]
    for key, resource in new.items():
        before = old.get(key, {}).get("Properties", {})
        after = resource.get("Properties", {})
        kind = resource["Type"]
        if (
            kind == "AWS::Lambda::EventSourceMapping"
            and not before.get("Enabled", True)
            and after.get("Enabled", True)
        ):
            return True
        if (
            kind == "AWS::Events::Rule"
            and before.get("State") == "DISABLED"
            and after.get("State") == "ENABLED"
        ):
            return True
        if (
            kind == "AWS::Lambda::Function"
            and before.get("ReservedConcurrentExecutions") == 0
            and after.get("ReservedConcurrentExecutions") != 0
        ):
            return True
    return False


def check_backlog(packet: dict, clients, *, require_empty=True) -> None:
    resources = packet["snapshots"]["amb-sandbox-MultiAgent"]["resources"]
    queues = [
        r["physical_id"]
        for r in resources
        if r["type"] == "AWS::SQS::Queue"
        and "JobExecutionQueue" in r["logical_id"]
        and "DLQ" not in r["logical_id"]
    ]
    tables = [
        r["physical_id"]
        for r in resources
        if r["type"] == "AWS::DynamoDB::Table" and "TaskRegistryTable" in r["logical_id"]
    ]
    if len(queues) != 1 or len(tables) != 1:
        raise ValueError("Reviewed worker queue and task table are required")
    attributes = [
        "ApproximateNumberOfMessages",
        "ApproximateNumberOfMessagesNotVisible",
        "ApproximateNumberOfMessagesDelayed",
    ]
    result = clients("sqs").get_queue_attributes(QueueUrl=queues[0], AttributeNames=attributes)[
        "Attributes"
    ]
    if any(name not in result for name in attributes) or (
        require_empty and any(result[name] != "0" for name in attributes)
    ):
        raise ValueError("Worker queue has pending or unknown work; review before activation")
    args = {"TableName": tables[0], "Select": "COUNT", "ConsistentRead": True, "Limit": 1}
    while True:
        page = clients("dynamodb").scan(**args)
        if "Count" not in page or (require_empty and page["Count"] != 0):
            raise ValueError("Persisted jobs require explicit work review before activation")
        if not page.get("LastEvaluatedKey"):
            break
        args["ExclusiveStartKey"] = page["LastEvaluatedKey"]


def validate_template_scope(name: str, desired: dict, previous: dict | None) -> None:
    if name not in {"ambient-agent-runtime", "amb-sandbox-MultiAgent"}:
        raise ValueError("Routine releases cannot modify administrator stacks")
    cf.validate_expansion(desired)
    resources = desired["Resources"]
    if name == "ambient-agent-runtime" and sorted(r["Type"] for r in resources.values()) != [
        "AWS::BedrockAgentCore::Runtime",
    ]:
        raise ValueError("Runtime release must contain only its reviewed runtime resource")
    if previous is None:
        return
    if set(resources) != set(previous["Resources"]):
        raise ValueError("Operational update cannot add or remove resources")


def require_admin_ceiling(directory, packet, clients) -> None:
    from scripts.release_settings import check_admin_snapshot

    check_admin_snapshot(directory, packet)
    if packet["stage"] == "application":
        desired = json.loads(cf.safe_file(directory, packet["templates"]["CDKToolkit"]).read_text())
        snapshot = packet["snapshots"]["CDKToolkit"]
        cf.snapshot_matches(directory, clients("cloudformation"), snapshot)
        if desired != previous_template(directory, packet, "CDKToolkit"):
            raise ValueError(
                "External administrator bootstrap boundary update required; prepare a fresh packet afterwards"
            )


def create_change(
    directory: Path,
    packet: dict,
    clients,
    journal,
    report,
    name: str,
    relative: str,
    packet_sha: str,
) -> dict:
    cfn = clients("cloudformation")
    desired = json.loads(cf.safe_file(directory, relative).read_text())
    previous = previous_template(directory, packet, name)
    validate_template_scope(name, desired, previous)
    if name == "amb-sandbox-MultiAgent":
        release_live.validate_application_iam(previous, desired, packet)
    snapshot = packet["snapshots"].get(name)
    current = cf.stack(cfn, snapshot["stack_id"] if snapshot else name)
    change_name = f"ambient-release-{name.lower()}-{packet_sha[:32]}"
    entry = {
        "stack_name": name,
        "stack_id": current["StackId"] if current else name,
        "change_set_name": change_name,
        "change_type": "UPDATE" if snapshot else "CREATE",
        "template": relative,
        "template_sha256": hashlib.sha256(
            cf.safe_file(directory, relative).read_bytes()
        ).hexdigest(),
        "parameters": snapshot.get("parameters", []) if snapshot else [],
        "role_arn": snapshot.get("role_arn") if snapshot else None,
        "capabilities": cf.capabilities(name),
        "create_client_token": "release-plan-" + packet_sha[:32],
    }
    report.stack(name, change_name)
    if previous == desired:
        cf.snapshot_matches(directory, cfn, snapshot)
        return {**entry, "change_type": "NOOP", "change_set_id": None, "changes": []}
    if name == "amb-sandbox-MultiAgent":
        entry.update(release_assets.prepare(directory, packet, desired, clients, journal))
    return submit_or_reuse(directory, packet, cfn, entry, desired, previous, journal, report)


def submit_or_reuse(directory, packet, cfn, entry, desired, previous, journal, report) -> dict:
    name = entry["stack_name"]
    validate_template_scope(name, desired, previous)
    operation = "prepare:" + name
    retained = journal.entry(operation)
    for key, value in {
        "name": entry["change_set_name"],
        "token": entry["create_client_token"],
        "template_sha256": entry["template_sha256"],
    }.items():
        if key in retained and retained[key] != value:
            raise ValueError("Preparation journal identity changed")
    observed = cf.describe_change(cfn, entry["stack_id"], entry["change_set_name"])
    if observed is None:
        if journal.entry(operation).get("requested"):
            raise RuntimeError("Previous preparation outcome is unknown; inspect before retry")
        if previous is None and cf.stack(cfn, name) is not None:
            raise ValueError("Refusing to adopt an unrelated runtime stack")
        journal.record(
            operation,
            requested=True,
            name=entry["change_set_name"],
            token=entry["create_client_token"],
            template_sha256=entry["template_sha256"],
        )
        request = {
            "StackName": entry["stack_id"],
            "ChangeSetName": entry["change_set_name"],
            "ChangeSetType": entry["change_type"],
            "TemplateBody": cf.encoded(desired).decode(),
            "Parameters": [
                {"ParameterKey": p["ParameterKey"], "UsePreviousValue": True}
                for p in entry["parameters"]
            ],
            "Capabilities": entry["capabilities"],
            "ClientToken": entry["create_client_token"],
            "Description": "Reviewed operational packet " + journal.data["packet_sha256"],
        }
        if name == "amb-sandbox-MultiAgent":
            request.pop("TemplateBody")
            request["TemplateURL"] = release_assets.template_url(
                entry["template_object"], packet["region"]
            )
        if entry["role_arn"]:
            request["RoleARN"] = entry["role_arn"]
        response = cfn.create_change_set(**request)
        entry["stack_id"], entry["change_set_id"] = response["StackId"], response["Id"]
        journal.record(operation, stack_id=entry["stack_id"], change_set_id=entry["change_set_id"])
        report.observe(change={"StackId": entry["stack_id"], "ChangeSetId": entry["change_set_id"]})
    elif not journal.entry(operation).get("requested"):
        raise ValueError("Existing change set lacks this transaction's retained intent")
    observed = cf.wait_prepared(
        cfn,
        entry["stack_id"],
        entry.get("change_set_id", entry["change_set_name"]),
        time.monotonic() + 300,
    )
    entry.update(stack_id=observed["StackId"], change_set_id=observed["ChangeSetId"])
    report.observe(
        change={
            "StackId": entry["stack_id"],
            "ChangeSetId": entry["change_set_id"],
            "Status": observed["Status"],
        }
    )
    result = release_change_rules.inspect_release_change(cfn, entry, desired, previous)
    if result["execution_status"] != "AVAILABLE":
        raise ValueError("Plan requires an unexecuted change set")
    return {**entry, "changes": result["changes"]}


def packet_authority(packet: dict) -> dict:
    from scripts.release_settings import authority_binding

    expected = authority_binding()
    if packet.get("schema") != 3 or packet.get("authority") != expected:
        raise ValueError("Release packet authority differs from the source-bound local SSO actor")
    return dict(expected)


def plan(directory: Path, packet: dict, clients, report) -> dict:
    authority = packet_authority(packet)
    result = None
    if (directory / "plan.json").exists():
        result = json.loads((directory / "plan.json").read_text())
        check_plan(directory, packet, result)
    require_admin_ceiling(directory, packet, clients)
    release_live.verify_authorization(directory, packet, {"change_sets": []}, clients, False)
    packet_sha = cf.packet_hash(directory, packet)
    if result is not None:
        check_context(directory, packet, clients)
        for entry in result["change_sets"]:
            if entry["change_type"] != "NOOP":
                observed = release_change_rules.inspect_release_change(
                    clients("cloudformation"),
                    entry,
                    expected_template(directory, entry),
                    previous_template(directory, packet, entry["stack_name"]),
                )
                if observed["execution_status"] != "AVAILABLE":
                    raise ValueError("Existing plan is no longer awaiting execution")
        return result
    check_context(directory, packet, clients)
    journal = cf.Journal(directory, packet_sha)
    result = {
        "schema": 2,
        "authority": authority,
        "stage": packet["stage"],
        "source_revision": packet["source_revision"],
        "account": packet["account"],
        "region": packet["region"],
        "packet_sha256": packet_sha,
        "expected_side_effects": packet.get("expected_side_effects", []),
        "change_sets": [],
        "files": {},
    }
    if packet["stage"] == "runtime":
        result["runtime"] = release_runtime.upload_runtime(
            directory, packet, clients, journal, report
        )
        relative = release_runtime.runtime_template(directory, packet, result["runtime"])
        template = json.loads(cf.safe_file(directory, relative).read_text())
        result["runtime"]["hardening"] = release_runtime.hardening_plan(template, packet_sha)
        targets = [("ambient-agent-runtime", relative)]
    else:
        report.checkpoint("check_backlog")
        check_backlog(packet, clients, require_empty=activation_required(directory, packet))
        targets = [(name, packet["templates"][name]) for name in ("amb-sandbox-MultiAgent",)]
    for name, relative in targets:
        entry = create_change(
            directory, packet, clients, journal, report, name, relative, packet_sha
        )
        result["change_sets"].append(entry)
        result["files"][relative] = entry["template_sha256"]
    cf.write_new(directory / "plan.json", result)
    return result


def check_plan(directory: Path, packet: dict, plan: dict) -> None:
    expected = {
        "schema": 2,
        "authority": packet_authority(packet),
        "stage": packet["stage"],
        "source_revision": packet["source_revision"],
        "account": packet["account"],
        "region": packet["region"],
        "packet_sha256": cf.packet_hash(directory, packet),
    }
    if any(plan.get(key) != value for key, value in expected.items()):
        raise ValueError("Plan identity differs from the approved packet")
    names = [entry["stack_name"] for entry in plan["change_sets"]]
    if names != (
        ["ambient-agent-runtime"] if packet["stage"] == "runtime" else ["amb-sandbox-MultiAgent"]
    ):
        raise ValueError("Unexpected release stack order or scope")
    cf.verify_plan_files(directory, plan)
    for entry in plan["change_sets"]:
        validate_template_scope(
            entry["stack_name"],
            expected_template(directory, entry),
            previous_template(directory, packet, entry["stack_name"]),
        )
    if packet["stage"] == "runtime":
        entry = plan["change_sets"][0]
        release_runtime.validate_hardening(
            expected_template(directory, entry),
            plan["packet_sha256"],
            plan.get("runtime", {}).get("hardening"),
        )


def apply(directory: Path, packet: dict, plan: dict, clients, report) -> None:
    deadline = time.monotonic() + 3000
    check_plan(directory, packet, plan)
    require_admin_ceiling(directory, packet, clients)
    release_runtime.verify_bucket_encryption(packet, clients)
    cfn = clients("cloudformation")
    check_context(
        directory, packet, clients, {entry["stack_name"] for entry in plan["change_sets"]}
    )
    journal = cf.Journal(directory, plan["packet_sha256"])
    if packet["stage"] == "application":
        report.checkpoint("check_backlog")
        check_backlog(packet, clients, require_empty=activation_required(directory, packet))
    for entry in plan["change_sets"]:
        preflight_change(directory, packet, plan, entry, cfn, journal)
    for entry in plan["change_sets"]:
        reconcile_change(directory, packet, plan, entry, cfn, journal, report, deadline)
    release_assets.verify_receipts(plan, packet["account"], clients)
    release_live.preflight(directory, packet, plan, clients)
    for entry in plan["change_sets"]:
        if time.monotonic() >= deadline:
            raise TimeoutError("Release operation deadline exhausted before execution")
        apply_change(directory, packet, plan, entry, cfn, journal, report, deadline)
    if packet["stage"] == "runtime":
        release_runtime.harden_runtime(directory, packet, plan, clients, journal, report, deadline)
    verify(directory, packet, plan, clients, report)


def reconcile_change(directory, packet, plan, entry, cfn, journal, report, deadline) -> None:
    if entry["change_type"] == "NOOP":
        return
    preflight_change(directory, packet, plan, entry, cfn, journal)
    observed = release_change_rules.inspect_release_change(
        cfn,
        entry,
        expected_template(directory, entry),
        previous_template(directory, packet, entry["stack_name"]),
    )
    if observed["execution_status"] in {"EXECUTE_IN_PROGRESS", "EXECUTE_COMPLETE"}:
        report.checkpoint("wait_create" if entry["change_type"] == "CREATE" else "wait_update")
        cf.wait_stack(
            cfn,
            entry["stack_id"],
            "CREATE_COMPLETE" if entry["change_type"] == "CREATE" else "UPDATE_COMPLETE",
            report,
            deadline,
        )
        verify_stack(cfn, entry, expected_template(directory, entry))


def execution_token(plan, name) -> str:
    return "release-exec-" + hashlib.sha256((cf.digest(plan) + name).encode()).hexdigest()[:40]


def preflight_change(directory, packet, plan, entry, cfn, journal) -> None:
    desired = expected_template(directory, entry)
    if entry["change_type"] == "NOOP":
        verify_stack(cfn, entry, desired)
        return
    observed = release_change_rules.inspect_release_change(
        cfn, entry, desired, previous_template(directory, packet, entry["stack_name"])
    )
    token = execution_token(plan, entry["stack_name"])
    retained = journal.entry("execute:" + entry["stack_name"])
    if retained and (
        retained.get("token") != token or retained.get("change_set_id") != entry["change_set_id"]
    ):
        raise ValueError("Execution journal binding changed")
    if observed["execution_status"] == "AVAILABLE":
        if retained.get("requested"):
            raise RuntimeError("Execution outcome is unknown; no blind retry")
        if entry["change_type"] == "CREATE":
            if cf.stack(cfn, entry["stack_id"])["StackStatus"] != "REVIEW_IN_PROGRESS":
                raise ValueError("Runtime reservation is not a fresh creation")
        else:
            cf.snapshot_matches(directory, cfn, packet["snapshots"][entry["stack_name"]])
    elif observed["execution_status"] not in {
        "EXECUTE_IN_PROGRESS",
        "EXECUTE_COMPLETE",
    } or not cf.execution_seen(cfn, entry["stack_id"], token):
        raise ValueError("Execution cannot be attributed to this plan")


def apply_change(directory, packet, plan, entry, cfn, journal, report, deadline) -> None:
    name = entry["stack_name"]
    report.stack(name, entry["change_set_name"])
    report.observe(change={"StackId": entry["stack_id"], "ChangeSetId": entry.get("change_set_id")})
    desired = expected_template(directory, entry)
    if entry["change_type"] == "NOOP":
        verify_stack(cfn, entry, desired)
        return
    observed = release_change_rules.inspect_release_change(
        cfn, entry, desired, previous_template(directory, packet, name)
    )
    token = execution_token(plan, name)
    operation = "execute:" + name
    if observed["execution_status"] == "AVAILABLE":
        if journal.entry(operation).get("requested"):
            raise RuntimeError("Execution outcome is unknown; no blind retry")
        if entry["change_type"] == "CREATE":
            current = cf.stack(cfn, entry["stack_id"])
            if current["StackStatus"] != "REVIEW_IN_PROGRESS":
                raise ValueError("Runtime reservation is not a fresh creation")
        else:
            cf.snapshot_matches(directory, cfn, packet["snapshots"][name])
        journal.record(operation, requested=True, token=token, change_set_id=entry["change_set_id"])
        report.checkpoint("execute_change_set")
        cfn.execute_change_set(
            StackName=entry["stack_id"],
            ChangeSetName=entry["change_set_id"],
            ClientRequestToken=token,
        )
    elif observed["execution_status"] not in {
        "EXECUTE_IN_PROGRESS",
        "EXECUTE_COMPLETE",
    } or not cf.execution_seen(cfn, entry["stack_id"], token):
        raise ValueError("Change set execution cannot be attributed to this approved plan")
    report.checkpoint("wait_create" if entry["change_type"] == "CREATE" else "wait_update")
    cf.wait_stack(
        cfn,
        entry["stack_id"],
        "CREATE_COMPLETE" if entry["change_type"] == "CREATE" else "UPDATE_COMPLETE",
        report,
        deadline,
    )
    verify_stack(cfn, entry, desired)
    journal.record(operation, completed=True)


def verify_stack(cfn, entry: dict, desired: dict) -> dict:
    current = cf.stack(cfn, entry["stack_id"])
    if current is None or current["StackStatus"] not in {"CREATE_COMPLETE", "UPDATE_COMPLETE"}:
        raise ValueError("Released stack is not complete")
    if current["StackId"] != entry["stack_id"] or current.get("RoleARN") != entry["role_arn"]:
        raise ValueError("Released stack identity or role changed")
    if cf.parameters(current.get("Parameters", [])) != cf.parameters(entry["parameters"]):
        raise ValueError("Released stack parameters changed")
    if cf.template(cfn, current["StackId"]) != desired:
        raise ValueError("Actual template does not match the approved release")
    return current


def verify(directory: Path, packet: dict, plan: dict, clients, report) -> dict:
    check_plan(directory, packet, plan)
    report.checkpoint("verify_release")
    cf.role_ids_match(clients, packet)
    results = {}
    for entry in plan["change_sets"]:
        current = verify_stack(
            clients("cloudformation"), entry, expected_template(directory, entry)
        )
        results[entry["stack_name"]] = {
            "stack_id": current["StackId"],
            "status": current["StackStatus"],
        }
    live = release_live.verify(directory, packet, plan, clients)
    return {
        "completed": True,
        "stage": packet["stage"],
        "stacks": results,
        "live": live,
        "model_invoked": False,
    }
