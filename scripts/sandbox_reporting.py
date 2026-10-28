"""Bounded, allowlisted sandbox operation receipts; never provider payload dumps."""

import argparse
import hashlib
import json
import os
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def utc_now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def token(value, pattern: str, limit: int = 256) -> str | None:
    return (
        value
        if isinstance(value, str) and len(value) <= limit and re.fullmatch(pattern, value)
        else None
    )


def error_kind(error: Exception) -> str:
    # Exception messages, provider reasons, request bodies and URLs are never retained.
    if isinstance(error, (TimeoutError, subprocess.TimeoutExpired)):
        return "TimeoutError"
    if isinstance(error, subprocess.CalledProcessError):
        return "CalledProcessError"
    if isinstance(error, ValueError):
        return "ValueError"
    if isinstance(error, RuntimeError):
        return "RuntimeError"
    return "OperationError"


PHASES = {
    "adapter_setup",
    "authentication",
    "adapter_finalization",
    "preflight",
    "identity_check",
    "frontend_dependencies",
    "frontend_audit",
    "frontend_build",
    "synthesis",
    "seal_assembly",
    "bootstrap_packet",
    "stack_preflight",
    "assume_deploy_role",
    "prepare_change_set",
    "execute_change_set",
    "wait_create",
    "delete_stack",
    "wait_delete",
    "release_prepare",
    "release_plan",
    "release_apply",
    "release_verify",
    "upload_artifact",
    "publish_assets",
    "wait_update",
    "runtime_ready",
    "harden_runtime",
    "verify_features",
    "invoke_smoke",
    "application_smoke",
    "snapshot_existing_stacks",
    "build_runtime_package",
    "prepare_operational_assembly",
    "upload_runtime_code",
    "check_backlog",
    "verify_release",
}
ERRORS = {"TimeoutError", "CalledProcessError", "ValueError", "RuntimeError", "OperationError"}
TIME = r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?Z"


def valid_fields(value, rules: dict, required=()) -> bool:
    return (
        isinstance(value, dict)
        and set(required) <= value.keys()
        and all(key in rules and rules[key](item) for key, item in value.items())
    )


def valid_items(value, predicate, limit: int) -> bool:
    return isinstance(value, list) and len(value) <= limit and all(map(predicate, value))


def valid_receipt(value, action: str, revision: str, account: str) -> bool:
    release = (
        re.fullmatch(r"release-(runtime|application)-(prepare|plan|apply|verify)", action)
        is not None
    )

    def timestamp(item):
        return token(item, TIME) is not None

    def cloud_id(kind):
        return lambda item: (
            token(
                item,
                rf"arn:aws:cloudformation:us-east-1:{re.escape(account)}:{kind}/[A-Za-z0-9/-]+",
            )
            is not None
        )

    def diagnostic(item):
        return valid_fields(
            item,
            {
                "read": lambda x: x in ("describe_stacks", "describe_change_set"),
                "result": lambda x: x in ("observed", "unavailable"),
                "error_type": lambda x: isinstance(x, str) and x in ERRORS,
            },
            ("read", "result"),
        )

    def stack(item):
        return valid_fields(
            item,
            {
                "stack_name": lambda x: (
                    x in ("amb-sandbox", "amb-sandbox-MultiAgent")
                    or release
                    and x in ("CDKToolkit", "ambient-agent-runtime")
                ),
                "last_observed_state": lambda x: token(x, r"[A-Z_]{1,64}") is not None,
                "change_set_name": lambda x: (
                    token(
                        x,
                        r"ambient-release-[a-z0-9-]{1,100}"
                        if release
                        else r"ambient-create-[0-9a-f]{32}",
                    )
                    is not None
                ),
                "stack_id": cloud_id("stack"),
                "change_set_id": cloud_id("changeSet"),
                "change_set_state": lambda x: token(x, r"[A-Z_]{1,64}") is not None,
                "observed_at": timestamp,
                "diagnostics": lambda x: valid_items(x, diagnostic, 2),
            },
            ("stack_name", "last_observed_state"),
        )

    def checkpoint(item):
        return valid_fields(
            item,
            {
                "phase": lambda x: isinstance(x, str) and x in PHASES,
                "at": timestamp,
            },
            ("phase", "at"),
        )

    rules = {
        "action": lambda x: x == action,
        "source_revision": lambda x: x == revision,
        "account": lambda x: x == account,
        "region": lambda x: x == "us-east-1",
        "completed": lambda x: isinstance(x, bool),
        "outcome": lambda x: x in ("incomplete", "failed", "succeeded"),
        "checkpoints": lambda x: valid_items(x, checkpoint, 64),
        "stacks": lambda x: valid_items(x, stack, 32 if release else 4),
        "phase": lambda x: isinstance(x, str) and x in PHASES,
        "assembly_sha256": lambda x: token(x, r"[0-9a-f]{64}") is not None,
        "error_type": lambda x: isinstance(x, str) and x in ERRORS,
        "adapter_status": lambda x: x in ("failure", "failed", "cancelled", "canceled", "success"),
    }
    if release:
        rules.update(
            {
                key: lambda x: token(x, r"[0-9a-f]{64}") is not None
                for key in ("packet_sha256", "plan_sha256")
            }
        )
    rules.update(
        {
            key: timestamp
            for key in ("started_at", "updated_at", "finished_at", "adapter_finished_at")
        }
    )
    return valid_fields(
        value,
        rules,
        (
            "action",
            "source_revision",
            "account",
            "region",
            "started_at",
            "updated_at",
            "completed",
            "outcome",
            "checkpoints",
            "stacks",
        ),
    )


class OperationReport:
    """Persist checkpoints before effects so interruption leaves visibly incomplete work."""

    def __init__(
        self, path: Path, action: str, revision: str, account: str, retained: dict | None = None
    ):
        self.path = path
        self.data = (
            retained
            if valid_receipt(retained, action, revision, account)
            else {
                "action": action,
                "source_revision": token(revision, r"[0-9a-f]{40}"),
                "account": token(account, r"[0-9]{12}"),
                "region": "us-east-1",
                "started_at": utc_now(),
                "completed": False,
                "outcome": "incomplete",
                "checkpoints": [],
                "stacks": [],
            }
        )
        self.current = None
        self.write()

    def write(self) -> None:
        self.data["updated_at"] = utc_now()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.data, indent=2) + "\n", encoding="utf-8")
        temporary.replace(self.path)

    def checkpoint(self, phase: str) -> None:
        self.data["phase"] = phase
        checkpoints = self.data["checkpoints"]
        checkpoints.append({"phase": phase, "at": utc_now()})
        del checkpoints[:-64]
        self.write()

    def assembly(self, directory: Path) -> None:
        review = directory / "review.json"
        if review.is_file():
            self.data["assembly_sha256"] = hashlib.sha256(review.read_bytes()).hexdigest()
            self.write()

    def stack(self, name: str, change_name: str | None = None) -> None:
        self.current = {"stack_name": name, "last_observed_state": "UNKNOWN"}
        if change_name:
            self.current["change_set_name"] = change_name
        self.data["stacks"].append(self.current)
        self.write()

    def observe(self, stack: dict | None = None, change: dict | None = None) -> None:
        if self.current is None:
            return
        for source, source_key, target_key, pattern in (
            (
                stack,
                "StackId",
                "stack_id",
                r"arn:aws:cloudformation:us-east-1:[0-9]{12}:stack/[A-Za-z0-9/-]+",
            ),
            (
                change,
                "StackId",
                "stack_id",
                r"arn:aws:cloudformation:us-east-1:[0-9]{12}:stack/[A-Za-z0-9/-]+",
            ),
            (
                change,
                "ChangeSetId",
                "change_set_id",
                r"arn:aws:cloudformation:us-east-1:[0-9]{12}:changeSet/[A-Za-z0-9/-]+",
            ),
            (stack, "StackStatus", "last_observed_state", r"[A-Z_]{1,64}"),
            (change, "Status", "change_set_state", r"[A-Z_]{1,64}"),
        ):
            value = token((source or {}).get(source_key), pattern)
            if value:
                self.current[target_key] = value
        self.current["observed_at"] = utc_now()
        self.write()

    def diagnostics(self, cfn) -> None:
        """At most two existing read APIs; no new provisioning or event-read grants."""
        if self.current is None:
            return
        reads = [
            (
                "describe_stacks",
                {"StackName": self.current.get("stack_id", self.current["stack_name"])},
            )
        ]
        if self.current.get("change_set_name"):
            reads.append(
                (
                    "describe_change_set",
                    {
                        "StackName": self.current.get("stack_id", self.current["stack_name"]),
                        "ChangeSetName": self.current.get(
                            "change_set_id", self.current["change_set_name"]
                        ),
                    },
                )
            )
        results = []
        for method, arguments in reads:
            try:
                result = getattr(cfn, method)(**arguments)
                if method == "describe_stacks":
                    self.observe(stack=result["Stacks"][0])
                else:
                    self.observe(change=result)
                results.append({"read": method, "result": "observed"})
            except Exception as error:
                results.append(
                    {"read": method, "result": "unavailable", "error_type": error_kind(error)}
                )
        self.current["diagnostics"] = results
        try:
            self.write()
        except OSError:
            pass  # Preserve the original operation failure if receipt storage fails.

    def finish(self, error: Exception | None = None) -> None:
        self.data["finished_at"] = utc_now()
        self.data["completed"] = error is None
        if error is None:
            self.data["outcome"] = "succeeded"
        else:
            self.data["error_type"] = error_kind(error)
            # A failed local command cannot certify the final cloud outcome.
            state = (self.current or {}).get("last_observed_state", "UNKNOWN")
            self.data["outcome"] = (
                "failed"
                if state.endswith("_FAILED") or state == "ROLLBACK_COMPLETE"
                else "incomplete"
            )
        self.write()


def reporting_failure(report=None) -> int:
    data = {"completed": False, "outcome": "incomplete", "reporting_error": True}
    if report and report.data.get("error_type") in ERRORS:
        data["error_type"] = report.data["error_type"]
    try:
        print(json.dumps(data))
    except OSError:
        pass
    return 1


def run_reported(path: Path, action: str, revision: str, account: str, operation) -> int:
    report = None
    try:
        report = OperationReport(path, action, revision, account)
        try:
            operation(report)
        except Exception as error:
            report.finish(error)
        else:
            report.finish()
        print(json.dumps(report.data))
        return 0 if report.data["completed"] else 1
    except Exception:
        return reporting_failure(report)


def adapter_main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["start", "finish"])
    parser.add_argument("--action", choices=["prepare", "deploy", "destroy"], required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument(
        "--phase",
        choices=["adapter_setup", "authentication", "adapter_finalization"],
        default="adapter_setup",
    )
    parser.add_argument(
        "--status",
        choices=["failure", "failed", "cancelled", "canceled", "success"],
        default="failure",
    )
    args = parser.parse_args()
    path = ROOT / "dist/verification/sandbox-operation.json"
    if args.command == "start":
        report = OperationReport(
            path, args.action, args.revision, os.environ.get("AWS_ACCOUNT_ID", "")
        )
        report.checkpoint(args.phase)
    else:
        try:
            data = json.loads(path.read_text()) if path.exists() else {}
        except (ValueError, OSError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        if data.get("action") != args.action or data.get("source_revision") != args.revision:
            report = OperationReport(
                path, args.action, args.revision, os.environ.get("AWS_ACCOUNT_ID", "")
            )
        else:
            report = OperationReport(
                path, args.action, args.revision, os.environ.get("AWS_ACCOUNT_ID", ""), data
            )
        report.data["adapter_status"] = args.status
        report.data["adapter_finished_at"] = utc_now()
        report.write()
    return 0


def main() -> int:
    try:
        return adapter_main()
    except Exception:
        return reporting_failure()


if __name__ == "__main__":
    raise SystemExit(main())
