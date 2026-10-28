"""Operational SSO roles have no entry point in either provider's pipeline source."""

import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
# Inspect both YAML keys and values: role selection can live in job environment,
# reusable-workflow inputs, shell commands, or top-level pipeline variables.
OPERATIONAL_BINDINGS = re.compile(
    r"scripts[./]operational_release|scripts[./]release_transport"
    r"|OPERATIONAL_(?:READ|PLAN|APPLY|VERIFY)_ROLE_ARN"
    r"|OPERATIONAL_(?:RELEASE|STAGE|RESUME|APPROVED|CONFIG)"
    r"|ambient-operational-(?:runtime|application|\$)"
    r"|(?:role|policy)/ambient-release/"
    r"|\bambient-release-(?:prepare|plan|apply|verify)\b"
)


def strings(value):
    if isinstance(value, dict):
        for key, item in value.items():
            yield from strings(key)
            yield from strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)
    elif isinstance(value, str):
        yield value


def operational_bindings(document):
    return [value for value in strings(document) if OPERATIONAL_BINDINGS.search(value)]


class ReleaseAdapterTests(unittest.TestCase):
    def test_no_provider_pipeline_can_select_an_operational_sso_role(self):
        paths = sorted((ROOT / ".github/workflows").glob("*.y*ml")) + [ROOT / ".gitlab-ci.yml"]
        self.assertGreater(len(paths), 1)
        for path in paths:
            with self.subTest(provider_file=path.name):
                self.assertEqual(operational_bindings(yaml.safe_load(path.read_text())), [])
        self.assertFalse((ROOT / ".github/workflows/agent-release.yml").exists())

    def test_role_bindings_are_detected_in_both_provider_shapes(self):
        cases = [
            {
                "jobs": {
                    "hidden": {
                        "env": {
                            "AWS_ROLE_ARN": "arn:aws:iam::123456789012:role/ambient-release/ambient-release-apply"
                        }
                    }
                }
            },
            {"release": {"script": ["export AWS_ROLE_ARN=$OPERATIONAL_PLAN_ROLE_ARN"]}},
            {
                "jobs": {
                    "hidden": {"steps": [{"run": "python -m scripts.operational_release apply"}]}
                }
            },
            {"variables": {"OPERATIONAL_RELEASE": "true"}},
            {"release": {"environment": "ambient-operational-$OPERATIONAL_STAGE-apply"}},
            {
                "jobs": {
                    "hidden": {"with": {"role-to-assume": "${{ vars.OPERATIONAL_APPLY_ROLE_ARN }}"}}
                }
            },
        ]
        for document in cases:
            with self.subTest(document=document):
                self.assertTrue(operational_bindings(document))

    def test_github_quality_ci_has_no_oidc_or_aws_authentication_step(self):
        for name in ("quality.yml", "ambient-mocked.yml"):
            document = yaml.safe_load((ROOT / ".github/workflows" / name).read_text())
            self.assertNotEqual(document.get("permissions", {}).get("id-token"), "write")
            for job in document["jobs"].values():
                self.assertNotEqual(job.get("permissions", {}).get("id-token"), "write")
                for step in job.get("steps", []):
                    self.assertNotIn("configure-aws-credentials", step.get("uses", ""))
            self.assertTrue(document["jobs"])

    def test_gitlab_quality_ci_and_legacy_sandbox_are_retained(self):
        document = yaml.safe_load((ROOT / ".gitlab-ci.yml").read_text())
        self.assertNotIn(".operational-release", document)
        self.assertFalse(any(name.startswith("operational-") for name in document))
        self.assertNotIn("id_tokens", document.get("default", {}))
        for name in ("quality", "ambient-mocked"):
            self.assertIn(name, document)
            self.assertNotIn("id_tokens", document[name])
            self.assertNotIn("extends", document[name])
            self.assertEqual(document[name]["stage"], "verify")
        for name in ("sandbox-prepare", "sandbox-deploy", "sandbox-destroy"):
            self.assertIn(name, document)
        self.assertTrue((ROOT / ".github/workflows/aws-sandbox.yml").is_file())

    def test_no_operational_ci_artifact_transport_remains(self):
        self.assertFalse((ROOT / "scripts/release_transport.py").exists())
        self.assertFalse((ROOT / "tests/test_release_transport.py").exists())
        for path in (ROOT / "scripts").glob("*.py"):
            self.assertNotRegex(
                path.read_text(), r"(?:from|import)\s+(?:scripts\.)?release_transport\b"
            )
