"""Module-size policy boundaries without depending on production layout."""

import importlib.util
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "check_size", Path(__file__).parents[1] / "scripts/check_size.py"
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class SizeTests(unittest.TestCase):
    def test_exact_limit_and_over_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "src").mkdir()
            file = root / "src/example.py"
            file.write_text("# comment\n" * 500)
            self.assertEqual(module.violations(root), [])
            file.write_text("# comment\n" * 501)
            self.assertIn("501 lines", module.violations(root)[0])

    def test_frontend_included_docs_excluded(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for folder in ["frontend/src", "docs"]:
                (root / folder).mkdir(parents=True)
                (root / folder / "example.ts").write_text("// comment\n" * 501)
            errors = module.violations(root)
            self.assertEqual(len(errors), 1)
            self.assertIn("frontend/src", errors[0])

    def test_maintained_application_and_check_roots_are_bounded(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            names = [
                "src/ambient_cell/platform/service.py",
                "src/ambient_cell/domain/model.py",
                "src/ambient_cell/agent/worker.py",
                "infrastructure/stacks/api.py",
                "checks/platform/test_api.py",
                "checks/agent/test_worker.py",
                "checks/infrastructure/test_stack.py",
                "tests/test_guard.py",
            ]
            for name in names:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("# comment\n" * 501)
            self.assertEqual(len(module.violations(root)), len(names))
