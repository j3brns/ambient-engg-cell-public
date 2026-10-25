"""Import verification rejects corrupt receipts before invoking Git."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKER = ROOT / "scripts/check_ambient_import.py"


class ImportReceiptDiagnosticsTests(unittest.TestCase):
    def assert_rejected(self, content, expected):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            receipt = root / "docs/evidence/ambient-import.json"
            receipt.parent.mkdir(parents=True)
            if content is not None:
                if isinstance(content, bytes):
                    receipt.write_bytes(content)
                else:
                    receipt.write_text(content)
            # Any attempt to invoke Git here must fail: validation owns this boundary.
            result = subprocess.run(
                [sys.executable, str(CHECKER)],
                cwd=root,
                env={**os.environ, "PATH": str(root / "no-executables")},
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("docs/evidence/ambient-import.json", result.stderr)
            self.assertIn(expected, result.stderr)
            self.assertNotIn("Traceback", result.stderr)
            self.assertNotIn("Verified", result.stdout)
            self.assertNotIn("FileNotFoundError", result.stderr)

    def test_missing_receipt_requires_explicit_generation(self):
        self.assert_rejected(None, "receipt is missing")

    def test_malformed_json_has_contextual_failure(self):
        self.assert_rejected("{", "invalid JSON")

    def test_invalid_encoding_has_contextual_failure(self):
        self.assert_rejected(b"\xff", "cannot read receipt")

    def test_non_object_receipts_fail_before_git(self):
        for value in [None, [], "receipt", 42, True]:
            with self.subTest(value=value):
                self.assert_rejected(json.dumps(value), "must be a JSON object")

    def test_missing_or_invalid_revision_cannot_select_a_git_ref(self):
        for value in [None, 1, True, "", "HEAD", "--help", "a" * 39, "g" * 40, "a" * 41]:
            with self.subTest(value=value):
                self.assert_rejected(
                    json.dumps({"import_commit": value}), "full 40-character commit SHA"
                )
        self.assert_rejected("{}", "full 40-character commit SHA")

    def test_unavailable_full_sha_is_rejected_in_a_real_repository(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "--quiet", str(root)], check=True, timeout=10)
            receipt = root / "docs/evidence/ambient-import.json"
            receipt.parent.mkdir(parents=True)
            receipt.write_text(json.dumps({"import_commit": "0" * 40}))
            result = subprocess.run(
                [sys.executable, str(CHECKER)],
                cwd=root,
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("not an available commit", result.stderr)
            self.assertIn("ambient-import.json", result.stderr)
            self.assertNotIn("Traceback", result.stderr)
            self.assertNotIn("Verified", result.stdout)

    def test_maintained_receipt_still_verifies_real_source_and_licence(self):
        result = subprocess.run(
            [sys.executable, str(CHECKER)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=120,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Verified 134 original upstream files", result.stdout)
        self.assertIn("Original import remains immutable", result.stdout)


if __name__ == "__main__":
    unittest.main()
