"""Exercise documentation enforcement against real Git index snapshots."""

import contextlib
import importlib.util
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/check_docs.py"


spec = importlib.util.spec_from_file_location("documentation_guard", SCRIPT)
documentation_guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(documentation_guard)


class GitDeadlineTests(unittest.TestCase):
    def test_git_command_has_deadline_and_does_not_swallow_timeout(self):
        with patch.object(
            documentation_guard.subprocess,
            "run",
            side_effect=subprocess.TimeoutExpired(["git", "status"], 30),
        ) as run:
            with self.assertRaises(subprocess.TimeoutExpired):
                documentation_guard.git("status", check=False)
        run.assert_called_once_with(["git", "status"], check=False, capture_output=True, timeout=30)

    def test_cli_reports_timeout_as_failure_without_traceback(self):
        stderr = io.StringIO()
        with (
            patch.object(sys, "argv", [str(SCRIPT)]),
            patch.object(
                documentation_guard.subprocess,
                "run",
                side_effect=subprocess.TimeoutExpired(["git", "rev-parse"], 30),
            ),
            contextlib.redirect_stderr(stderr),
        ):
            result = documentation_guard.main()
        self.assertEqual(result, 1)
        self.assertIn("Documentation check failed:", stderr.getvalue())
        self.assertIn("timed out", stderr.getvalue())
        self.assertNotIn("Traceback", stderr.getvalue())


class DocumentationGuardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.invalid")
        for name in (
            "README.md",
            "docs/BRIEF.md",
            "docs/DESIGN.md",
            "docs/QUALITY.md",
            "docs/DEVELOPMENT.md",
        ):
            self.write(name, "# Initial documentation\n")
        self.write("src/example.py", "value = 1\n")
        self.git("add", ".")
        self.git("commit", "-qm", "baseline")

    def git(self, *args):
        return (
            subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)
            .stdout.decode()
            .strip()
        )

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)

    def check_guard(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args], cwd=self.root, capture_output=True, text=True
        )

    def source_change(self):
        self.write("src/example.py", "value = 2\n")
        self.git("add", "src/example.py")

    def test_maintained_layout_routes_to_owning_document(self):
        cases = {
            "src/ambient_cell/platform/api.py": "docs/DESIGN.md",
            "src/ambient_cell/domain/model.py": "docs/DESIGN.md",
            "src/ambient_cell/agent/worker.py": "docs/DESIGN.md",
            "frontend/src/App.tsx": "docs/DESIGN.md",
            "infrastructure/stacks/api.py": "docs/DEVELOPMENT.md",
            "agent/Dockerfile": "docs/DEVELOPMENT.md",
            "frontend/package.json": "docs/DEVELOPMENT.md",
            ".github/workflows/check.yml": "docs/DEVELOPMENT.md",
            "scripts/check.py": "docs/QUALITY.md",
            "checks/platform/test_api.py": "docs/QUALITY.md",
            "checks/agent/test_worker.py": "docs/QUALITY.md",
            "checks/infrastructure/test_stack.py": "docs/QUALITY.md",
        }
        before = {name: b"# Initial documentation\n" for name in documentation_guard.REQUIRED}
        for name, document in cases.items():
            with self.subTest(name=name):
                after = {**before, name: b"new content\n"}
                self.assertTrue(
                    any(document in e for e in documentation_guard.validate(before, after))
                )
                after[document] = b"# Explanation of changed contract\n"
                self.assertEqual(documentation_guard.validate(before, after), [])

    def test_lockfile_change_requires_setup_documentation(self):
        self.write("uv.lock", "version = 1\n")
        self.git("add", "uv.lock")
        self.assertEqual(self.check_guard().returncode, 1)
        self.write("docs/DEVELOPMENT.md", "# Locked tooling setup\n")
        self.git("add", "docs/DEVELOPMENT.md")
        self.assertEqual(self.check_guard().returncode, 0)

    def test_source_without_staged_docs_fails(self):
        self.source_change()
        self.assertEqual(self.check_guard().returncode, 1)

    def test_unstaged_docs_cannot_bypass(self):
        self.source_change()
        self.write("docs/DESIGN.md", "# Updated behaviour\n")
        self.assertEqual(self.check_guard().returncode, 1)

    def test_staged_docs_allow_source_change(self):
        self.source_change()
        self.write("docs/DESIGN.md", "# Updated behaviour\n")
        self.git("add", "docs/DESIGN.md")
        self.assertEqual(self.check_guard().returncode, 0)

    def test_whitespace_only_documentation_fails(self):
        self.source_change()
        self.write("docs/DESIGN.md", "#  Initial documentation\n\n")
        self.git("add", "docs/DESIGN.md")
        self.assertEqual(self.check_guard().returncode, 1)

    def test_deleted_required_document_fails(self):
        self.git("rm", "docs/BRIEF.md")
        self.assertEqual(self.check_guard().returncode, 1)

    def test_documentation_only_is_allowed(self):
        self.write("docs/BRIEF.md", "# Revised brief\n")
        self.git("add", "docs/BRIEF.md")
        self.assertEqual(self.check_guard().returncode, 0)

    def test_unstaged_link_target_does_not_count(self):
        self.write("docs/BRIEF.md", "[Missing](missing.md)\n")
        self.write("docs/missing.md", "# Not staged\n")
        self.git("add", "docs/BRIEF.md")
        self.assertEqual(self.check_guard().returncode, 1)

    def test_ci_range_uses_committed_content(self):
        base = self.git("rev-parse", "HEAD")
        self.source_change()
        self.write("docs/DESIGN.md", "# Updated behaviour\n")
        self.git("add", "docs/DESIGN.md")
        self.git("commit", "-qm", "change")
        head = self.git("rev-parse", "HEAD")
        self.write("docs/DESIGN.md", "[Broken](missing.md)\n")
        self.assertEqual(self.check_guard("--base", base, "--head", head).returncode, 0)

    def test_footnote_prose_is_not_a_reference_link_target(self):
        self.write(
            "docs/BRIEF.md", "Claim.[^session]\n\n[^session]: session context, not a file path.\n"
        )
        self.git("add", "docs/BRIEF.md")
        self.assertEqual(self.check_guard().returncode, 0)

    def test_footnote_does_not_hide_broken_reference_link(self):
        self.write(
            "docs/BRIEF.md",
            "Claim.[^session] [Reference][target]\n\n[^session]: session context.\n[target]: missing.md\n",
        )
        self.git("add", "docs/BRIEF.md")
        result = self.check_guard()
        self.assertEqual(result.returncode, 1)
        self.assertIn("missing link target: missing.md", result.stderr)
        self.assertNotIn("missing link target: session", result.stderr)

    def test_reference_link_missing_target_fails(self):
        self.write("docs/BRIEF.md", "[Reference][target]\n\n[target]: missing.md\n")
        self.git("add", "docs/BRIEF.md")
        result = self.check_guard()
        self.assertEqual(result.returncode, 1)
        self.assertIn("missing link target", result.stderr)

    def test_reference_link_staged_target_passes(self):
        self.write("docs/BRIEF.md", '[Reference][target]\n\n[target]: <target.md> "Title"\n')
        self.write("docs/target.md", "# Target\n")
        self.git("add", "docs")
        self.assertEqual(self.check_guard().returncode, 0)

    def test_ci_each_commit_requires_its_own_docs(self):
        base = self.git("rev-parse", "HEAD")
        self.write("docs/DESIGN.md", "# Earlier documentation\n")
        self.git("add", "docs/DESIGN.md")
        self.git("commit", "-qm", "docs first")
        self.source_change()
        self.git("commit", "-qm", "source without docs")
        head = self.git("rev-parse", "HEAD")
        result = self.check_guard("--base", base, "--head", head)
        self.assertEqual(result.returncode, 1)
        self.assertIn(head[:12], result.stderr)

    def test_ci_merge_checks_integration_commit_not_second_parent(self):
        base = self.git("rev-parse", "HEAD")
        project_branch = self.git("branch", "--show-current")
        self.git("checkout", "-qb", "feature")
        self.source_change()
        self.git("commit", "-qm", "feature source before integration docs")
        feature = self.git("rev-parse", "HEAD")
        self.git("checkout", "-q", project_branch)
        self.git("merge", "--no-ff", "--no-commit", "feature")
        self.write("docs/DESIGN.md", "# Integrated feature behaviour\n")
        self.git("add", "docs/DESIGN.md")
        self.git("commit", "-qm", "integrate feature with documentation")
        head = self.git("rev-parse", "HEAD")
        result = self.check_guard("--base", base, "--head", head)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(feature[:12], result.stderr)

    def test_ci_unrelated_upstream_import_preserves_project_commit_checks(self):
        base = self.git("rev-parse", "HEAD")
        project_branch = self.git("branch", "--show-current")
        self.git("checkout", "--orphan", "upstream-source")
        self.git("rm", "-rf", ".")
        self.write("src/foreign.py", "foreign = True\n")
        self.git("add", ".")
        self.git("commit", "-qm", "foreign root without project documents")
        foreign = self.git("rev-parse", "HEAD")
        self.git("checkout", "-q", project_branch)
        self.git("merge", "--allow-unrelated-histories", "--no-commit", "-s", "ours", foreign)
        self.git("read-tree", "--prefix=upstream/ambient/", "-u", foreign)
        self.git("commit", "-qm", "import upstream snapshot")
        imported = self.git("rev-parse", "HEAD")
        for range_base in (base, "0" * 40):
            result = self.check_guard("--base", range_base, "--head", imported)
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.git("show", "HEAD:upstream/ambient/src/foreign.py"), "foreign = True")
        self.source_change()
        self.git("commit", "-qm", "project change missing documentation")
        undocumented = self.git("rev-parse", "HEAD")
        self.write("docs/DESIGN.md", "# Later documentation cannot repair earlier commit\n")
        self.git("add", "docs/DESIGN.md")
        self.git("commit", "-qm", "later project documentation")
        result = self.check_guard("--base", base, "--head", self.git("rev-parse", "HEAD"))
        self.assertEqual(result.returncode, 1)
        self.assertIn(undocumented[:12], result.stderr)
        self.assertNotIn(foreign[:12], result.stderr)

    def test_ci_initial_zero_base_checks_root_commit(self):
        head = self.git("rev-parse", "HEAD")
        self.assertEqual(self.check_guard("--base", "0" * 40, "--head", head).returncode, 0)

    def test_wrong_document_does_not_satisfy_source_change(self):
        self.source_change()
        self.write("docs/QUALITY.md", "# Different concern\n")
        self.git("add", "docs/QUALITY.md")
        self.assertEqual(self.check_guard().returncode, 1)


if __name__ == "__main__":
    unittest.main()
