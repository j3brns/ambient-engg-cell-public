"""Produce an approval packet for release IAM roles and GitHub settings, offline."""

import argparse
import hashlib
import json
import re
from pathlib import Path

from infrastructure.release_commissioning import environment_plan, synthesize, validate_settings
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
    plan = environment_plan(settings, operational)
    (inputs / "github-environments.json").write_bytes(canonical(plan))
    documents = build_permissions(settings["permissions"])
    (inputs / "permissions.json").write_bytes(canonical(documents))
    template = synthesize(settings, inputs / "assembly")
    compact_template = canonical(template)
    if len(compact_template) > 51200:
        raise ValueError("Commissioning template exceeds direct review limit")
    (inputs / "commissioning-template.json").write_bytes(compact_template)
    review = {
        "schema": 1,
        "source_revision": revision,
        "account": settings["permissions"]["account"],
        "region": "us-east-1",
        "repository": settings["repository"],
        "repository_id": settings["repository_id"],
        "files": inventory(output),
        "approved": False,
        "scope": {
            "new_roles": 4,
            "new_boundaries": 4,
            "github_environments": 8,
            "gitlab_enabled": False,
            "existing_resource_updates": [],
        },
        "authority_notes": [
            "Plan can conditionally publish approved new objects and prepare change sets, not execute or assume roles.",
            "Apply can rewrite the exact runtime role and two boundary documents. Misuse could delegate administrator-equivalent authority to that runtime; namespace limits do not enforce policy contents.",
            "Runtime creation and Lambda mapping enumeration require wildcard resources; source review and region conditions remain material safeguards.",
            "Read-only metadata includes the dedicated application and CDK qualifier namespaces.",
            "KMS use is limited to the current AWS-managed S3 key via S3/account/encryption-context conditions; key policies are not changed.",
            "The existing GitHub OIDC provider, application stacks, toolkit, assets and legacy role trust are preserved.",
            "All API requests in the GitHub plan are proposals; no role or environment is configured by this command.",
        ],
    }
    raw = canonical(review)
    (output / "commissioning.json").write_bytes(raw)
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
    if review.get("schema") != 1 or review.get("source_revision") != revision:
        raise ValueError("Commissioning source mismatch")
    if review.get("files") != inventory(output):
        raise ValueError("Commissioning packet files changed")
    settings = json.loads((output / "inputs/settings.json").read_text())
    validate_settings(settings)
    if review["account"] != settings["permissions"]["account"]:
        raise ValueError("Commissioning target mismatch")
    return review


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "verify"))
    parser.add_argument("--revision", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--settings", type=Path)
    parser.add_argument("--operational-config", type=Path)
    parser.add_argument("--approved-sha256", default="")
    args = parser.parse_args()
    try:
        if args.action == "prepare":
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
