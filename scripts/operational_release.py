"""Approval-bound operational release; adapters marshal inputs, this owner executes."""

import argparse
import hashlib
import json
import os
import re
import subprocess
from contextlib import contextmanager
from pathlib import Path

from scripts.sandbox_reporting import OperationReport, reporting_failure, utc_now

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "dist/verification/operational-release.json"
ACTIONS = ("prepare", "plan", "apply", "verify")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate release field")
        result[key] = value
    return result


def decode(value: str) -> dict:
    if len(value) > 16_000_000:
        raise ValueError("Release input exceeds size bound")
    result = json.loads(value, object_pairs_hook=unique_object)
    if not isinstance(result, dict):
        raise ValueError("Release input must be an object")
    return result


def require_source(revision: str) -> None:
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Exact source revision required")
    head = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, timeout=30
    ).strip()
    changes = subprocess.check_output(
        ["git", "status", "--porcelain", "--untracked-files=all"],
        cwd=ROOT,
        text=True,
        timeout=30,
    )
    if head != revision or changes:
        raise ValueError("Release requires the exact clean checked-out source")


def read_plan(directory: Path, packet: dict, approved: str) -> dict:
    path = directory / "plan.json"
    if not re.fullmatch(r"[0-9a-f]{64}", approved) or path.is_symlink():
        raise ValueError("Exact plan approval required")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != approved:
        raise ValueError("Release plan approval mismatch")
    plan = decode(data.decode())
    if plan.get("schema") != 1 or any(
        plan.get(key) != packet[key] for key in ("source_revision", "stage", "account", "region")
    ):
        raise ValueError("Plan identity does not match packet")
    if (
        plan.get("packet_sha256")
        != hashlib.sha256((directory / "packet.json").read_bytes()).hexdigest()
    ):
        raise ValueError("Plan belongs to a different packet")
    verify_plan_files(directory, plan.get("files"))
    return plan


def verify_plan_files(directory: Path, files: object) -> None:
    if not isinstance(files, dict) or not files:
        raise ValueError("Plan file inventory required")
    for name, expected in files.items():
        if (
            not isinstance(name, str)
            or not re.fullmatch(r"[A-Za-z0-9_./-]+", name)
            or Path(name).is_absolute()
            or ".." in Path(name).parts
            or not isinstance(expected, str)
            or not re.fullmatch(r"[0-9a-f]{64}", expected)
        ):
            raise ValueError("Unsafe plan file inventory")
        target = directory
        for part in Path(name).parts:
            target /= part
            if target.is_symlink():
                raise ValueError("Plan files must not use symlinks")
        if not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest() != expected:
            raise ValueError("Reviewed plan file changed")


def validate(args, action: str) -> tuple[dict, dict | None]:
    from scripts.release_packet import verify_packet

    require_source(args.revision)
    packet = verify_packet(args.directory, args.revision, args.approved_sha256, args.stage)
    if packet["account"] != os.environ.get("AWS_ACCOUNT_ID") or packet["region"] != "us-east-1":
        raise ValueError("Release target does not match configured environment")
    plan = (
        read_plan(args.directory, packet, args.approved_plan_sha256)
        if action in ("apply", "verify")
        else None
    )
    return packet, plan


def clients(service: str):
    import boto3
    from botocore.config import Config

    # Mutations are reconciled by the cloud owner, never blindly retried by the SDK.
    return boto3.client(
        service,
        region_name="us-east-1",
        config=Config(connect_timeout=5, read_timeout=30, retries={"total_max_attempts": 1}),
    )


def identity(account: str) -> None:
    if not re.fullmatch(r"[0-9]{12}", account):
        raise ValueError("Configure AWS_ACCOUNT_ID")
    if clients("sts").get_caller_identity()["Account"] != account:
        raise ValueError("Wrong release AWS account")


def adapter(args, action: str) -> int:
    retained = None
    if args.command == "adapter-finish" or args.phase == "authentication":
        try:
            retained = decode(REPORT.read_text())
        except (OSError, ValueError):
            pass
    report = OperationReport(
        REPORT, action, args.revision, os.environ.get("AWS_ACCOUNT_ID", ""), retained
    )
    if args.command == "adapter-start":
        report.checkpoint(args.phase)
    else:
        report.data["adapter_status"] = args.status
        report.data["adapter_finished_at"] = utc_now()
        # Adapter success does not manufacture operation completion; failed setup
        # or finalization cannot retain a misleading successful release outcome.
        if args.status != "success":
            report.data["completed"] = False
            report.data["outcome"] = "incomplete"
        report.write()
    return 0


def record_identity(report: OperationReport, directory: Path, include_plan=False) -> None:
    report.data["packet_sha256"] = hashlib.sha256(
        (directory / "packet.json").read_bytes()
    ).hexdigest()
    if include_plan:
        report.data["plan_sha256"] = hashlib.sha256(
            (directory / "plan.json").read_bytes()
        ).hexdigest()
    report.write()


def execute(args, report: OperationReport) -> None:
    if args.command == "prepare":
        from scripts.release_packet import prepare, validate_config

        require_source(args.revision)
        raw = (
            args.config.read_text()
            if args.config
            else os.environ.get("OPERATIONAL_CONFIG_JSON", "")
        )
        config = validate_config(decode(raw))
        account = os.environ.get("AWS_ACCOUNT_ID", "")
        if config.get("account") != account or config.get("region") != "us-east-1":
            raise ValueError("Release config target mismatch")
        report.checkpoint("identity_check")
        identity(account)
        report.checkpoint("release_prepare")
        prepare(args.directory, args.revision, config, args.stage, clients, report)
        record_identity(report, args.directory)
        print(
            "Packet SHA256:",
            hashlib.sha256((args.directory / "packet.json").read_bytes()).hexdigest(),
        )
        return
    packet, plan = validate(args, args.command)
    record_identity(report, args.directory, plan is not None)
    report.checkpoint("identity_check")
    identity(packet["account"])
    from scripts import release_cloud

    report.checkpoint("release_" + args.command)
    if args.command == "plan":
        release_cloud.plan(args.directory, packet, clients, report)
        record_identity(report, args.directory, True)
        print(
            "Plan SHA256:", hashlib.sha256((args.directory / "plan.json").read_bytes()).hexdigest()
        )
    elif args.command == "apply":
        release_cloud.apply(args.directory, packet, plan, clients, report)
    else:
        from scripts.release_verify import verify_features

        infrastructure = release_cloud.verify(args.directory, packet, plan, clients, report)
        report.checkpoint("verify_features")
        features = verify_features(
            args.directory, packet, clients, report, args.token_file, args.invoke_smoke
        )
        output = REPORT.parent / "operational-acceptance.json"
        output.write_text(
            json.dumps({"infrastructure": infrastructure, "features": features}, indent=2)
        )
        print(
            json.dumps(
                {
                    "infrastructure_verified": True,
                    "feature_acceptance": features.get("accepted") is True,
                    "full_application_acceptance": features.get("full_application_acceptance")
                    is True,
                }
            )
        )
        if features.get("failed") or args.invoke_smoke and not features.get("accepted"):
            raise RuntimeError("Requested feature verification did not complete successfully")


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument(
        "command", choices=(*ACTIONS, "validate", "adapter-start", "adapter-finish")
    )
    result.add_argument("--action", choices=ACTIONS)
    result.add_argument("--for-action", choices=("plan", "apply", "verify"))
    result.add_argument("--stage", choices=("runtime", "application"), required=True)
    result.add_argument("--revision", required=True)
    result.add_argument("--directory", type=Path, default=ROOT / "dist/operational-release")
    result.add_argument("--config", type=Path)
    result.add_argument(
        "--approved-sha256", default=os.environ.get("OPERATIONAL_APPROVED_PACKET_SHA256", "")
    )
    result.add_argument(
        "--approved-plan-sha256", default=os.environ.get("OPERATIONAL_APPROVED_PLAN_SHA256", "")
    )
    result.add_argument(
        "--phase", choices=("adapter_setup", "authentication"), default="adapter_setup"
    )
    result.add_argument(
        "--status",
        choices=("success", "failure", "failed", "cancelled", "canceled"),
        default="failure",
    )
    result.add_argument("--token-file", type=Path)
    result.add_argument("--invoke-smoke", action="store_true")
    return result


@contextmanager
def release_lock():
    """Prevent two local attempts from overwriting the same journal and receipt."""
    import fcntl

    REPORT.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(
        REPORT.parent / ".operational-release.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600
    )
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def finish_failure(report: OperationReport, error: Exception) -> None:
    if report.current is not None:
        try:
            report.diagnostics(clients("cloudformation"))
        except Exception:
            pass  # Preserve the original failure when diagnostics are unavailable.
    report.finish(error)


def main() -> int:
    report = None
    try:
        args = parser().parse_args()
        if args.command.startswith("adapter-"):
            if args.action is None:
                raise ValueError("Adapter action required")
            return adapter(args, f"release-{args.stage}-{args.action}")
        if args.command == "validate":
            if args.for_action is None:
                raise ValueError("Validation target action required")
            validate(args, args.for_action)
            retained = decode(REPORT.read_text()) if REPORT.exists() else None
            report = OperationReport(
                REPORT,
                f"release-{args.stage}-{args.for_action}",
                args.revision,
                os.environ.get("AWS_ACCOUNT_ID", ""),
                retained,
            )
            record_identity(report, args.directory, args.for_action in ("apply", "verify"))
            return 0
        with release_lock():
            report = OperationReport(
                REPORT,
                f"release-{args.stage}-{args.command}",
                args.revision,
                os.environ.get("AWS_ACCOUNT_ID", ""),
            )
            report.checkpoint("preflight")
            try:
                execute(args, report)
            except Exception as error:
                finish_failure(report, error)
            else:
                report.finish()
            print(json.dumps(report.data))
            return 0 if report.data["completed"] else 1
    except BlockingIOError:
        print(json.dumps({"completed": False, "outcome": "incomplete", "busy": True}))
        return 1
    except Exception:
        return reporting_failure(report)


if __name__ == "__main__":
    raise SystemExit(main())
