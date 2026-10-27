"""Produce an approval packet for release IAM roles and local SSO authority, offline."""

import argparse
import hashlib
import json
import re
from pathlib import Path

from infrastructure.release_commissioning import authority_plan, synthesize, validate_settings
from infrastructure.release_permissions import build_permissions
from scripts.release_packet import canonical, inventory, require_source, unlinked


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
                "packet_sha256": packet_sha,
                "runtime_arn": packet["runtime"]["arn"],
                "callers": packet["runtime"]["callers"],
                "caller_role_ids": packet["runtime"]["caller_role_ids"],
            }
        )
    )
    review = {
        **summary,
        "schema": 2,
        "kind": "administrator_boundary_update",
        "release_packet_sha256": packet_sha,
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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "verify", "boundary"))
    parser.add_argument("--revision", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--settings", type=Path)
    parser.add_argument("--release-directory", type=Path)
    parser.add_argument("--packet-sha256", default="")
    parser.add_argument("--operational-config", type=Path)
    parser.add_argument("--approved-sha256", default="")
    args = parser.parse_args()
    try:
        if args.action == "boundary":
            if args.release_directory is None:
                raise ValueError("Source-bound application packet required")
            digest = prepare_boundary(
                args.output, args.revision, args.release_directory, args.packet_sha256
            )
            print(
                json.dumps({"admin_boundary_sha256": digest, "approved": False, "applied": False})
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
    except Exception:
        print(
            json.dumps(
                {"completed": False, "applied": False, "error": "CommissioningValidationError"}
            )
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
