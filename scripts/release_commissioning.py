"""Produce an approval packet for release IAM roles and local SSO authority, offline."""

import argparse
import hashlib
import json
import os
import re
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from infrastructure.release_commissioning import (
    authority_plan,
    synthesize,
    validate_admin_template,
    validate_settings,
)
from infrastructure.release_permissions import build_permissions
from scripts.release_admin_verify import prepare_commissioning_update
from scripts.release_packet import canonical, inventory, require_source, unlinked


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class AdminReport:
    """Small sanitized receipt used before and during administrator changes."""

    def __init__(self, path: Path, action: str, revision: str):
        self.path = path
        self.current = None
        self.data = {
            "action": action,
            "source_revision": revision,
            "started_at": _now(),
            "updated_at": _now(),
            "completed": False,
            "outcome": "incomplete",
            "checkpoints": [],
            "stacks": [],
        }
        self.write()

    def write(self) -> None:
        self.data["updated_at"] = _now()
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.data, indent=2) + "\n")
        temporary.replace(self.path)

    def checkpoint(self, phase: str) -> None:
        if phase not in {
            "admin_preflight",
            "admin_plan",
            "admin_apply",
            "admin_wait",
            "admin_verify",
        }:
            raise ValueError("Unknown administrator phase")
        self.data["phase"] = phase
        self.data["checkpoints"].append({"phase": phase, "at": _now()})
        self.write()

    def stack(self, name: str, change_name: str) -> None:
        self.current = {
            "stack_name": name,
            "change_set_name": change_name,
            "last_observed_state": "UNKNOWN",
        }
        self.data["stacks"].append(self.current)
        self.write()

    def observe(self, stack=None, change=None) -> None:
        if self.current is None:
            return
        for source, key, target in (
            (stack, "StackId", "stack_id"),
            (stack, "StackStatus", "last_observed_state"),
            (change, "StackId", "stack_id"),
            (change, "ChangeSetId", "change_set_id"),
            (change, "Status", "change_set_state"),
        ):
            value = (source or {}).get(key)
            if isinstance(value, str) and len(value) <= 2048:
                self.current[target] = value
        self.current["observed_at"] = _now()
        self.write()

    def finish(self, error=None) -> None:
        self.data["finished_at"] = _now()
        self.data["completed"] = error is None
        self.data["outcome"] = "succeeded" if error is None else "incomplete"
        if error is not None:
            self.data["error_type"] = (
                type(error).__name__
                if type(error).__name__ in {"ValueError", "RuntimeError", "TimeoutError"}
                else "OperationError"
            )
        self.write()


@contextmanager
def _admin_lock(directory: Path):
    """Serialize administrator attempts that share a packet and journal."""
    import fcntl

    descriptor = os.open(
        directory / ".admin-operation.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600
    )
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(descriptor)


def prepare(output: Path, revision: str, settings: dict, operational: dict) -> str:
    require_source(revision)
    validate_settings(settings)
    unlinked(output)
    if output.exists():
        raise ValueError("Use a fresh commissioning packet directory")
    output.mkdir(parents=True, mode=0o700)
    inputs = output / "inputs"
    inputs.mkdir()
    (inputs / "settings.json").write_bytes(canonical(settings))
    plan = authority_plan(settings, operational)
    (inputs / "local-authority.json").write_bytes(canonical(plan))
    documents = build_permissions(settings["permissions"])
    (inputs / "permissions.json").write_bytes(canonical(documents))
    template = synthesize(settings, inputs / "assembly")
    compact_template = canonical(template)
    if len(compact_template) > 51200:
        raise ValueError("Commissioning template exceeds direct review limit")
    (inputs / "commissioning-template.json").write_bytes(compact_template)
    review = {
        "schema": 3,
        "source_revision": revision,
        "account": settings["permissions"]["account"],
        "region": "us-east-1",
        "repository": settings["repository"],
        "repository_id": settings["repository_id"],
        "authority_mode": settings["authority_mode"],
        "source_role_arn": settings["source_role_arn"],
        "source_role_id": settings["source_role_id"],
        "files": inventory(output),
        "approved": False,
        "scope": {
            "new_roles": 5,
            "routine_roles": 4,
            "runtime_execution_roles": 1,
            "new_boundaries": 5,
            "service_linked_roles": 1,
            "iam_resource_count": 11,
            "github_environments": 0,
            "gitlab_enabled": False,
            "existing_resource_updates": [],
        },
        "authority_notes": [
            "Plan can conditionally publish approved new objects and prepare change sets, not execute or assume roles.",
            "Routine roles explicitly deny IAM administration and cannot mutate toolkit/admin stacks; fixed runtime IAM and application ceilings require a separate administrator-approved change.",
            "Runtime creation and Lambda mapping enumeration require wildcard resources; source review and region conditions remain material safeguards.",
            "Read-only metadata includes the dedicated application and CDK qualifier namespaces.",
            "KMS use is limited to the current AWS-managed S3 key via S3/account/encryption-context conditions; key policies are not changed.",
            "Existing identity providers, application stacks, toolkit, assets and legacy role trust are preserved. The passed executor must retain source-defined boundary-immutability denies.",
            "Only the exact reviewed SSO role may assume action roles; preflight must compare its ARN and RoleId. No role or environment is configured by this command.",
        ],
    }
    raw = canonical(review)
    (output / "commissioning.json").write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


def prepare_boundary(output: Path, revision: str, release: Path, packet_sha: str) -> str:
    """Export a sealed admin-only boundary proposal; never call AWS or grant CI access."""
    from scripts.release_packet import artifact, verify_packet
    from scripts.release_settings import admin_review

    require_source(revision)
    packet = verify_packet(release, revision, packet_sha, "application")
    snapshot = packet["snapshots"]["CDKToolkit"]
    original = json.loads(artifact(release, snapshot["template"]).read_text())
    desired = json.loads(artifact(release, packet["templates"]["CDKToolkit"]).read_text())
    summary = admin_review(packet, original, desired)
    unlinked(output)
    if output.exists():
        raise ValueError("Use a fresh administrator boundary review directory")
    output.mkdir(parents=True, mode=0o700)
    inputs = output / "inputs"
    inputs.mkdir()
    (inputs / "existing-template.json").write_bytes(canonical(original))
    (inputs / "desired-template.json").write_bytes(canonical(desired))
    (inputs / "release-identity.json").write_bytes(
        canonical(
            {
                "account": packet["account"],
                "packet_sha256": packet_sha,
                "application_boundary_arn": packet["config"]["application_boundary_arn"],
                "executor_role_arn": snapshot["role_arn"],
                "runtime_arn": packet["runtime"]["arn"],
                "callers": packet["runtime"]["callers"],
                "caller_role_ids": packet["runtime"]["caller_role_ids"],
            }
        )
    )
    (inputs / "toolkit-snapshot.json").write_bytes(canonical(snapshot))
    authorization = json.loads(artifact(release, snapshot["authorization"]).read_text())
    (inputs / "toolkit-authorization.json").write_bytes(canonical(authorization))
    review = {
        **summary,
        "schema": 2,
        "kind": "administrator_boundary_update",
        "release_packet_sha256": packet_sha,
        "authority": packet["authority"],
        "approved": False,
        "role_arn": snapshot["role_arn"],
        "parameters": snapshot["parameters"],
        "use_previous_parameters": True,
        "routine_execution_forbidden": True,
        "files": inventory(output),
        "execution_requirements": [
            "Use separately approved administrator credentials, never a routine release identity.",
            "Refresh immutable stack ID, all previous parameters and the complete existing template.",
            "Review an UPDATE change set with only SandboxApplicationBoundary.PolicyDocument modified in place.",
            "Preserve all toolkit resources, other policies and assets; stop on drift or unexpected changes.",
            "After execution verify the default policy and prepare a NEW application packet.",
        ],
    }
    raw = canonical(review)
    (output / "admin-boundary.json").write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


def verify(output: Path, revision: str, approved: str) -> dict:
    require_source(revision)
    unlinked(output / "commissioning.json")
    if not re.fullmatch(r"[0-9a-f]{64}", approved):
        raise ValueError("Exact commissioning approval digest required")
    raw = (output / "commissioning.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != approved:
        raise ValueError("Commissioning packet approval mismatch")
    review = json.loads(raw)
    if review.get("schema") != 3 or review.get("source_revision") != revision:
        raise ValueError("Commissioning source mismatch")
    if review.get("files") != inventory(output):
        raise ValueError("Commissioning packet files changed")
    settings = json.loads((output / "inputs/settings.json").read_text())
    validate_settings(settings)
    template = json.loads((output / "inputs/commissioning-template.json").read_text())
    validate_admin_template(template, settings)
    if any(
        review.get(key) != settings[key]
        for key in (
            "authority_mode",
            "source_role_arn",
            "source_role_id",
            "repository",
            "repository_id",
        )
    ):
        raise ValueError("Commissioning source authority mismatch")
    if review["account"] != settings["permissions"]["account"]:
        raise ValueError("Commissioning target mismatch")
    return review


def _approved_review(kind: str, output: Path, revision: str, approved: str) -> dict:
    require_source(revision)
    if not re.fullmatch(r"[0-9a-f]{64}", approved):
        raise ValueError("Exact administrator review approval required")
    names = {
        "commissioning": "commissioning.json",
        "boundary": "admin-boundary.json",
        "commissioning-update": "admin-commissioning-update.json",
    }
    name = names[kind]
    raw = (output / name).read_bytes()
    if hashlib.sha256(raw).hexdigest() != approved:
        raise ValueError("Administrator review approval mismatch")
    review = json.loads(raw)
    if review.get("source_revision") != revision:
        raise ValueError("Administrator review source mismatch")
    if kind == "commissioning":
        verify(output, revision, approved)
    else:
        from scripts.release_admin_operations import _input

        _input(kind, output, review)
    return review


def _approved_plan(kind: str, output: Path, review: dict, approved: str) -> dict:
    from scripts.release_admin_operations import check_plan

    if not re.fullmatch(r"[0-9a-f]{64}", approved):
        raise ValueError("Exact administrator plan approval required")
    raw = (output / "admin-plan.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != approved:
        raise ValueError("Administrator plan approval mismatch")
    plan = json.loads(raw)
    check_plan(kind, output, review, plan)
    return plan


def _admin_clients(profile: str, review: dict):
    import boto3

    from infrastructure.release_commissioning import validate_source_role
    from scripts.operational_release import assumed_identity, sdk_client

    if not profile:
        raise ValueError("Explicit local SSO profile required")
    settings = json.loads(
        (Path(__file__).resolve().parents[1] / "config/operational-commissioning.json").read_text()
    )
    authority = {
        key: review.get(key) for key in ("authority_mode", "source_role_arn", "source_role_id")
    }
    if review.get("authority") is not None:
        authority = review["authority"]
    expected = {key: settings[key] for key in authority}
    if authority != expected or authority.get("authority_mode") != "local-sso":
        raise ValueError("Administrator authority differs from source")
    session = boto3.Session(profile_name=profile, region_name="us-east-1")
    sts = sdk_client(session, "sts")
    account = settings["permissions"]["account"]
    role_name = settings["source_role_arn"].rsplit("/", 1)[-1]
    assumed_identity(sts.get_caller_identity(), account, role_name, settings["source_role_id"])
    role = sdk_client(session, "iam").get_role(RoleName=role_name)["Role"]
    validate_source_role(settings, role)
    return lambda service: sdk_client(session, service)


def _run_admin(args) -> int:
    try:
        with _admin_lock(args.output):
            return _run_admin_locked(args)
    except BlockingIOError:
        print(json.dumps({"completed": False, "applied": False, "busy": True}))
        return 1


def _run_admin_locked(args) -> int:
    from scripts import release_admin_operations as operation

    review = _approved_review(args.kind, args.output, args.revision, args.approved_sha256)
    plan = (
        _approved_plan(args.kind, args.output, review, args.approved_plan_sha256)
        if args.action == "apply"
        else None
    )
    report = AdminReport(
        args.output / "admin-operation.json", f"admin-{args.kind}-{args.action}", args.revision
    )
    try:
        report.checkpoint("admin_preflight")
        clients = _admin_clients(args.profile, review)
        if args.action == "plan":
            plan = operation.plan(args.kind, args.output, review, clients, report)
            digest = hashlib.sha256((args.output / "admin-plan.json").read_bytes()).hexdigest()
            print(json.dumps({"admin_plan_sha256": digest, "executed": False}))
        else:
            operation.apply(args.kind, args.output, review, plan, clients, report)
            verification = json.loads((args.output / "admin-verification.json").read_text())
            print(
                json.dumps(
                    {
                        "applied": True,
                        "kind": args.kind,
                        "stack_verified": verification.get("template_matches") is True,
                        "live_iam_authorization_verified": verification.get(
                            "live_iam_authorization_verified"
                        )
                        is True,
                    }
                )
            )
    except Exception as error:
        report.finish(error)
        print(
            json.dumps(
                {
                    "completed": False,
                    "applied": None,
                    "outcome": "incomplete",
                    "error_type": report.data["error_type"],
                }
            )
        )
        return 1
    report.finish()
    return 0


def _run_other(args) -> int:
    if args.action == "cleanup-runtime":
        from scripts.release_admin_recovery import run

        return run(
            args.output,
            args.revision,
            args.profile,
            args.approved_sha256,
            args.approved_plan_sha256,
        )
    if args.action == "boundary":
        if args.release_directory is None:
            raise ValueError("Source-bound application packet required")
        digest = prepare_boundary(
            args.output, args.revision, args.release_directory, args.packet_sha256
        )
        print(json.dumps({"admin_boundary_sha256": digest, "approved": False, "applied": False}))
    elif args.action == "commissioning-update":
        if args.previous_review_directory is None or args.desired_review_directory is None:
            raise ValueError("Historical and desired commissioning packets required")
        digest = prepare_commissioning_update(
            args.output,
            args.revision,
            args.previous_review_directory,
            args.previous_review_sha256,
            args.previous_plan_sha256,
            args.desired_review_directory,
            args.desired_review_sha256,
        )
        print(
            json.dumps(
                {
                    "admin_commissioning_update_sha256": digest,
                    "approved": False,
                    "applied": False,
                }
            )
        )
    elif args.action == "prepare":
        if args.settings is None or args.operational_config is None:
            raise ValueError("Settings and operational config required")
        digest = prepare(
            args.output,
            args.revision,
            json.loads(args.settings.read_text()),
            json.loads(args.operational_config.read_text()),
        )
        print(json.dumps({"commissioning_sha256": digest, "approved": False}))
    else:
        verify(args.output, args.revision, args.approved_sha256)
        print(json.dumps({"verified": True, "applied": False}))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=(
            "prepare",
            "verify",
            "boundary",
            "commissioning-update",
            "cleanup-runtime",
            "plan",
            "apply",
        ),
    )
    parser.add_argument("--revision", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--kind", choices=("commissioning", "boundary", "commissioning-update"))
    parser.add_argument("--profile", default=os.environ.get("AWS_PROFILE", "ambient"))
    parser.add_argument("--settings", type=Path)
    parser.add_argument("--release-directory", type=Path)
    parser.add_argument("--packet-sha256", default="")
    parser.add_argument("--previous-review-directory", type=Path)
    parser.add_argument("--previous-review-sha256", default="")
    parser.add_argument("--previous-plan-sha256", default="")
    parser.add_argument("--desired-review-directory", type=Path)
    parser.add_argument("--desired-review-sha256", default="")
    parser.add_argument("--operational-config", type=Path)
    parser.add_argument("--approved-sha256", default="")
    parser.add_argument("--approved-plan-sha256", default="")
    args = parser.parse_args()
    try:
        if args.action in ("plan", "apply"):
            if args.kind is None:
                raise ValueError("Administrator operation kind required")
            return _run_admin(args)
        return _run_other(args)
    except Exception:
        print(
            json.dumps(
                {"completed": False, "applied": False, "error": "CommissioningValidationError"}
            )
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
