"""A completed heuristic report is distinct from a successful/complete scan."""

import copy
import importlib.util
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "check_ubs", Path(__file__).parents[1] / "scripts/check_ubs.py"
)
ubs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ubs)


class ScannerTests(unittest.TestCase):
    def setUp(self):
        self.counts = dict(files=2, critical=1, warning=0, info=0)
        self.report = {
            "scanners": [dict(language="python", **self.counts)],
            "totals": self.counts.copy(),
        }

    def test_completed_findings_are_retained_for_review(self):
        ubs.validate_scan(self.report, 2, 1)

    def test_empty_inventory_fails(self):
        with self.assertRaises(ValueError):
            ubs.validate_scan(self.report, 0, 1)

    def test_incomplete_or_wrong_inventory_fails(self):
        for change in [
            {"files": 1},
            {"status": "failed"},
            {"module_error": "missing"},
            {"files": True},
        ]:
            report = copy.deepcopy(self.report)
            report["scanners"][0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                ubs.validate_scan(report, 2, 1)

    def test_mismatched_totals_and_crashed_scanner_fail(self):
        report = copy.deepcopy(self.report)
        report["totals"]["critical"] = 0
        with self.assertRaises(ValueError):
            ubs.validate_scan(report, 2, 1)
        with self.assertRaises(ValueError):
            ubs.validate_scan(self.report, 2, 2)

    def test_failure_without_findings_is_not_success(self):
        report = {
            "scanners": [dict(language="python", files=2, critical=0, warning=0, info=0)],
            "totals": dict(files=2, critical=0, warning=0, info=0),
        }
        with self.assertRaises(ValueError):
            ubs.validate_scan(report, 2, 1)

    def test_boolean_totals_are_not_integer_counts(self):
        report = copy.deepcopy(self.report)
        report["totals"]["critical"] = True
        with self.assertRaises(ValueError):
            ubs.validate_scan(report, 2, 1)

    def test_duplicate_report_keys_are_rejected(self):
        with self.assertRaises(ValueError):
            ubs.unique_pairs([("files", 2), ("files", 1)])

    def test_nonobject_scanner_is_rejected(self):
        with self.assertRaises(ValueError):
            ubs.validate_scan({"scanners": ["failed"]}, 2, 0)

    def test_inventory_includes_every_nested_application_module(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = {"roots": ["src", "scripts", "infrastructure"]}
            names = [
                "src/ambient_cell/platform/api.py",
                "src/ambient_cell/platform/adapters/storage.py",
                "src/ambient_cell/domain/model.py",
                "src/ambient_cell/agent/runner.py",
                "infrastructure/stacks/application.py",
                "scripts/check.py",
            ]
            for name in names + ["checks/test_api.py", "frontend/src/main.ts"]:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("# source\n")
            actual = [
                path.relative_to(root).as_posix() for path in ubs.selected_files(root, config)
            ]
            self.assertEqual(actual, sorted(names))

    def test_inventory_rejects_symlink_in_application(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "src").mkdir()
            (root / "target.py").write_text("value = 1\n")
            (root / "src/link.py").symlink_to(root / "target.py")
            with self.assertRaisesRegex(ValueError, "symbolic links"):
                ubs.selected_files(root, {"roots": ["src"]})
