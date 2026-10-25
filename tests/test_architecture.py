"""Dependency checks must reject real boundary violations, including nested imports."""

import tempfile
import unittest
from pathlib import Path

from scripts.check_architecture import violations


class ArchitectureTests(unittest.TestCase):
    def test_domain_rejects_sdk_and_cross_layer_imports(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "src/ambient_cell/domain"
            package.mkdir(parents=True)
            (package / "policy.py").write_text("import datetime\ndef f():\n    import boto3\n")
            self.assertEqual(len(violations(root)), 1)
            (package / "policy.py").write_text("from ambient_cell.platform import scheduler\n")
            self.assertEqual(len(violations(root)), 1)
            (package / "policy.py").write_text(
                "from ambient_cell.domain.schedule import next_run\n"
            )
            self.assertEqual(violations(root), [])

    def test_platform_and_agent_cannot_import_each_other(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for owner, other in [("platform", "agent"), ("agent", "platform")]:
                package = root / "src/ambient_cell" / owner
                package.mkdir(parents=True)
                (package / "module.py").write_text(f"import ambient_cell.{other}.implementation\n")
            self.assertEqual(len(violations(root)), 2)
            for owner, other in [("platform", "agent"), ("agent", "platform")]:
                (root / "src/ambient_cell" / owner / "module.py").write_text(
                    f"from ..{other} import implementation\n"
                )
            self.assertEqual(len(violations(root)), 2)

    def test_platform_cannot_bypass_boundary_through_framework_vendor_import(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "src/ambient_cell/platform"
            package.mkdir(parents=True)
            (package / "module.py").write_text("from langchain.agents import create_agent\n")
            self.assertEqual(len(violations(root)), 1)
