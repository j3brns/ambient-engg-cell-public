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


class OperationReport:
    """Persist checkpoints before effects so interruption leaves visibly incomplete work."""

    def __init__(
        self, path: Path, action: str, revision: str, account: str, retained: dict | None = None
    ):
        self.path = path
        self.data = retained or {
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


def main() -> int:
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


if __name__ == "__main__":
    raise SystemExit(main())
