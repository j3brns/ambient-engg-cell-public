"""Exercise the adapters' retained receipts without credentials or provider execution."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REVISION = "a" * 40


class SandboxAdapterTests(unittest.TestCase):
    def setUp(self):
        self.github = (ROOT / ".github/workflows/aws-sandbox.yml").read_text()
        self.gitlab = (ROOT / ".gitlab-ci.yml").read_text()

    def command(self, provider, verb, phase=None):
        text = self.github if provider == "github" else self.gitlab
        lines = re.findall(r"python3? -m scripts\.sandbox_reporting [^\n]+", text)
        return next(
            line
            for line in lines
            if f"sandbox_reporting {verb} " in line and (phase is None or phase in line)
        )

    def retained_failure(self, provider, action, phase, status):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "scripts").mkdir()
            shutil.copy(ROOT / "scripts/sandbox_reporting.py", root / "scripts")
            environment = {
                **os.environ,
                "PATH": f"{Path(sys.executable).parent}{os.pathsep}{os.environ.get('PATH', '')}",
                "OPERATION": action,
                "SANDBOX_OPERATION": action,
                "GITHUB_SHA": REVISION,
                "CI_COMMIT_SHA": REVISION,
                "ADAPTER_STATUS": status,
                "CI_JOB_STATUS": status,
                "AWS_ACCOUNT_ID": "123456789012",
            }
            start = subprocess.run(
                ["bash", "-eu", "-c", self.command(provider, "start", phase) + "\nexit 1"],
                cwd=root,
                env=environment,
                capture_output=True,
                text=True,
            )
            self.assertEqual(start.returncode, 1, start.stderr)
            # A successful preflight must not be retained as the deployment result.
            verification = root / "dist/verification/sandbox-verify.json"
            verification.write_text(json.dumps({"action": "verify", "completed": True}))
            finish = subprocess.run(
                ["bash", "-eu", "-c", self.command(provider, "finish")],
                cwd=root,
                env=environment,
                capture_output=True,
                text=True,
            )
            self.assertEqual(finish.returncode, 0, finish.stderr)
            report = json.loads((root / "dist/verification/sandbox-operation.json").read_text())
            self.assertEqual(report["action"], action)
            self.assertEqual(report["source_revision"], REVISION)
            self.assertFalse(report["completed"])
            self.assertEqual(report["phase"], phase)
            self.assertIn("adapter_status", report)
            self.assertTrue(json.loads(verification.read_text())["completed"])
            return report

    def test_both_adapters_retain_preparation_setup_failure(self):
        for provider, status in (("github", "failure"), ("gitlab", "failed")):
            with self.subTest(provider=provider):
                self.retained_failure(provider, "prepare", "adapter_setup", status)

    def test_both_adapters_retain_auth_failure_after_successful_verify(self):
        for provider, status in (("github", "failure"), ("gitlab", "failed")):
            with self.subTest(provider=provider):
                self.retained_failure(provider, "deploy", "authentication", status)

    def test_both_adapters_retain_cancellation(self):
        for provider, status in (("github", "cancelled"), ("gitlab", "canceled")):
            with self.subTest(provider=provider):
                self.retained_failure(provider, "destroy", "authentication", status)

    def test_github_initializes_before_setup_and_finalizes_before_upload(self):
        for name, following in (("prepare", "delivery"), ("delivery", None)):
            job = self.github.split(f"  {name}:\n", 1)[1]
            if following:
                job = job.split(f"  {following}:\n", 1)[0]
            self.assertLess(job.index("sandbox_reporting start"), job.index("actions/setup-python"))
            self.assertLess(
                job.index("sandbox_reporting finish"), job.index("Retain operation evidence")
            )
            self.assertIn("name: Finalize adapter evidence\n        if: always()", job)
            self.assertIn("name: Retain operation evidence\n        if: always()", job)
            self.assertIn("if-no-files-found: error", job)
        delivery = self.github.split("  delivery:\n", 1)[1]
        self.assertLess(
            delivery.index("sandbox_delivery verify"), delivery.index("--phase authentication")
        )
        self.assertLess(
            delivery.index("--phase authentication"), delivery.index("uses: aws-actions/")
        )

    def test_gitlab_initializes_before_setup_and_always_retains_all_actions(self):
        template = self.gitlab.split(".sandbox-delivery:\n", 1)[1].split("sandbox-prepare:\n", 1)[0]
        self.assertLess(template.index("sandbox_reporting start"), template.index("apt-get update"))
        self.assertIn("after_script:\n  - python -m scripts.sandbox_reporting finish", template)
        for action in ("prepare", "deploy", "destroy"):
            job = self.gitlab.split(f"sandbox-{action}:\n", 1)[1].split("\nsandbox-", 1)[0]
            self.assertIn(f"SANDBOX_OPERATION: {action}", job)
            self.assertIn("artifacts:\n    when: always", job)
            self.assertIn("dist/verification/sandbox-*.json", job)
            if action != "prepare":
                self.assertLess(job.index("--phase authentication"), job.index("umask 077"))


if __name__ == "__main__":
    unittest.main()
