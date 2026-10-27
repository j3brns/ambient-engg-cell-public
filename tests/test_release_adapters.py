"""Provider release contracts: fail before credentials and retain unknown outcomes."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
ACCOUNT = "123456789012"
ROLES = {
    action: f"arn:aws:iam::{ACCOUNT}:role/{action}"
    for action in ("prepare", "plan", "apply", "verify")
}


class ReleaseAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.github = yaml.safe_load((ROOT / ".github/workflows/agent-release.yml").read_text())
        cls.gitlab = yaml.safe_load((ROOT / ".gitlab-ci.yml").read_text())

    def test_github_selects_exact_role_and_rejects_missing_action_role(self):
        step = next(
            step
            for step in self.github["jobs"]["release"]["steps"]
            if step.get("id") == "selected-role"
        )
        for action, role in ROLES.items():
            for missing in (False, True):
                with (
                    self.subTest(action=action, missing=missing),
                    tempfile.TemporaryDirectory() as directory,
                ):
                    output = Path(directory) / "output"
                    role_variables = dict(
                        zip(
                            ("READ_ROLE", "PLAN_ROLE", "APPLY_ROLE", "VERIFY_ROLE"),
                            ROLES.values(),
                            strict=True,
                        )
                    )
                    if missing:
                        role_variables[
                            next(key for key, value in role_variables.items() if value == role)
                        ] = ""
                    result = subprocess.run(
                        ["bash", "-eu", "-c", step["run"]],
                        env={
                            **os.environ,
                            **role_variables,
                            "OPERATION": action,
                            "AWS_ACCOUNT_ID": ACCOUNT,
                            "GITHUB_OUTPUT": str(output),
                        },
                        capture_output=True,
                        text=True,
                    )
                    if missing:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertFalse(output.exists())
                    else:
                        self.assertEqual(result.returncode, 0, result.stderr)
                        self.assertEqual(output.read_text(), f"arn={role}\n")

    def test_gitlab_invalid_packet_exits_before_token_or_role_selection(self):
        script = self.gitlab[".operational-release"]["script"][0]
        for action in ("plan", "apply", "verify"):
            with self.subTest(action=action), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                (root / ".venv/bin").mkdir(parents=True)
                python = root / ".venv/bin/python"
                python.write_text('#!/bin/sh\nprintf "%s\\n" "$*" > arguments\nexit 7\n')
                python.chmod(0o700)
                result = subprocess.run(
                    ["bash", "-eu", "-c", script],
                    cwd=root,
                    env={
                        "PATH": os.environ["PATH"],
                        "OPERATION": action,
                        "OPERATIONAL_STAGE": "runtime",
                        "CI_COMMIT_SHA": "a" * 40,
                    },
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(result.returncode, 7, result.stderr)
                self.assertIn(f"validate --for-action {action}", (root / "arguments").read_text())

    def test_github_order_and_unconditional_retention(self):
        job = self.github["jobs"]["release"]
        steps = job["steps"]

        def index(name):
            return next(i for i, step in enumerate(steps) if step.get("name") == name)

        self.assertLess(
            index("Record operation before setup"), index("Install locked release dependencies")
        )
        self.assertLess(
            index("Require successful same-source release run"),
            index("Download preceding release packet and plan"),
        )
        self.assertLess(
            index("Download preceding release packet and plan"),
            index("Validate packet and approvals before authentication"),
        )
        self.assertLess(
            index("Validate packet and approvals before authentication"),
            index("Obtain action-specific temporary credentials"),
        )
        for name in (
            "Finalize adapter evidence",
            "Retain release packet and plan",
            "Retain operation evidence",
        ):
            self.assertEqual(steps[index(name)]["if"], "always()")
        self.assertNotEqual(
            steps[index("Retain release packet and plan")]["with"]["name"],
            steps[index("Retain operation evidence")]["with"]["name"],
        )
        self.assertEqual(
            job["concurrency"], {"group": "ambient-sandbox-delivery", "cancel-in-progress": False}
        )
        self.assertEqual(job["if"], "github.ref == 'refs/heads/main'")
        for variable in ("OPERATIONAL_APPROVED_PACKET_SHA256", "OPERATIONAL_APPROVED_PLAN_SHA256"):
            self.assertEqual(job["env"][variable], "${{ vars." + variable + " }}")

    def test_gitlab_manual_same_pipeline_chain_and_shared_lock(self):
        shared = self.gitlab[".operational-release"]
        self.assertEqual(shared["resource_group"], "ambient-sandbox-delivery")
        self.assertFalse(shared["interruptible"])
        self.assertIn("adapter-start", shared["before_script"][0])
        self.assertIn("adapter-finish", shared["after_script"][0])
        self.assertEqual(shared["artifacts"]["when"], "always")
        self.assertIn("dist/verification/operational-*.json", shared["artifacts"]["paths"])
        self.assertEqual(shared["rules"][0]["when"], "manual")
        self.assertFalse(shared["rules"][0]["allow_failure"])
        self.assertIn("$CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH", shared["rules"][0]["if"])
        previous = None
        for action in ROLES:
            job = self.gitlab[f"operational-{action}"]
            self.assertEqual(job["variables"]["OPERATION"], action)
            self.assertEqual(
                job["needs"],
                [] if previous is None else [{"job": f"operational-{previous}", "artifacts": True}],
            )
            self.assertEqual(
                job["environment"]["name"], f"ambient-operational-$OPERATIONAL_STAGE-{action}"
            )
            previous = action

    def test_adapters_do_not_enable_model_or_authenticated_smoke(self):
        for path in (".github/workflows/agent-release.yml", ".gitlab-ci.yml"):
            text = (ROOT / path).read_text()
            self.assertNotIn("--invoke-smoke", text)
            self.assertNotIn("--token-file", text)
        shared = self.gitlab[".operational-release"]["script"][0]
        for variable in ("READ", "PLAN", "APPLY", "VERIFY"):
            self.assertIn(f"OPERATIONAL_{variable}_ROLE_ARN", shared)


if __name__ == "__main__":
    unittest.main()
