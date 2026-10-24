"""Tests of the repository's stricter OKF profile, not general OKF conformance."""

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "knowledge", Path(__file__).parents[1] / "scripts/check_knowledge.py"
)
knowledge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(knowledge)


class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "index.md").write_text("# Index\n[A](a.md)\n")
        (self.root / "log.md").write_text("# Log\n## 2026-10-24\n* Initial corpus.\n")
        self.write("a.md", "A", "See [B](b.md). Claim.[^s]\n\n[^s]: Source\n")
        self.write("b.md", "B", "B content")

    def write(self, path, title, body, **overrides):
        meta = dict(
            type="Concept",
            title=title,
            description="Test",
            status="draft",
            sources=[dict(id="s", resource="https://example.org/source")],
        )
        meta.update(overrides)
        (self.root / path).write_text("---\n" + json.dumps(meta) + "\n---\n" + body)

    def test_deterministic_graph_has_links_sources_and_digests(self):
        graph = knowledge.compile_bundle(self.root)
        self.assertIn({"from": "a", "to": "b", "kind": "link"}, graph["edges"])
        self.assertEqual(
            knowledge.serialise(graph), knowledge.serialise(knowledge.compile_bundle(self.root))
        )
        self.assertEqual(len(graph["pages"]["a.md"]), 64)

    def test_missing_link_rejected(self):
        self.write("a.md", "A", "[missing](missing.md)")
        with self.assertRaisesRegex(ValueError, "missing link"):
            knowledge.compile_bundle(self.root)

    def test_footnote_must_match_source(self):
        self.write("a.md", "A", "Claim.[^invented]")
        with self.assertRaisesRegex(ValueError, "not a source id"):
            knowledge.compile_bundle(self.root)

    def test_missing_local_source_rejected(self):
        self.write("a.md", "A", "", sources=[dict(id="s", resource="missing.md")])
        with self.assertRaisesRegex(ValueError, "missing source"):
            knowledge.compile_bundle(self.root)

    def test_bundle_relative_sources_and_links(self):
        self.write("a.md", "A", "[B](/b.md)", sources=[dict(id="s", resource="b.md")])
        self.assertIn(
            {"from": "a", "to": "b", "kind": "source"}, knowledge.compile_bundle(self.root)["edges"]
        )

    def test_nested_relative_source_resolves_from_document(self):
        (self.root / "concepts").mkdir()
        self.write(
            "concepts/child.md",
            "Child",
            "Child claim.[^parent]\n\n[^parent]: Parent source",
            sources=[dict(id="parent", resource="../b.md")],
        )
        graph = knowledge.compile_bundle(self.root)
        self.assertIn({"from": "concepts/child", "to": "b", "kind": "source"}, graph["edges"])

    def test_nested_root_source_resolves_from_bundle(self):
        (self.root / "concepts").mkdir()
        self.write("concepts/child.md", "Child", "", sources=[dict(id="s", resource="/b.md")])
        graph = knowledge.compile_bundle(self.root)
        self.assertIn({"from": "concepts/child", "to": "b", "kind": "source"}, graph["edges"])

    def test_path_escape_rejected(self):
        self.write("a.md", "A", "[bad](../private.md)")
        with self.assertRaisesRegex(ValueError, "escapes"):
            knowledge.compile_bundle(self.root)

    def test_invalid_status_and_duplicate_sources_rejected(self):
        self.write("a.md", "A", "", status="approved")
        with self.assertRaisesRegex(ValueError, "lifecycle"):
            knowledge.compile_bundle(self.root)
        self.write(
            "a.md", "A", "", sources=[dict(id="s", resource="b.md"), dict(id="s", resource="b.md")]
        )
        with self.assertRaisesRegex(ValueError, "duplicate"):
            knowledge.compile_bundle(self.root)

    def test_reference_style_link_checked(self):
        self.write("a.md", "A", "[missing][x]\n\n[x]: absent.md")
        with self.assertRaisesRegex(ValueError, "missing link"):
            knowledge.compile_bundle(self.root)

    def test_cli_check_detects_missing_and_stale_graph(self):
        command = [
            sys.executable,
            str(Path(__file__).parents[1] / "scripts/check_knowledge.py"),
            "--root",
            str(self.root),
        ]
        missing = subprocess.run(command + ["--check"], capture_output=True)
        self.assertNotEqual(missing.returncode, 0)
        self.assertEqual(subprocess.run(command, capture_output=True).returncode, 0)
        self.assertEqual(subprocess.run(command + ["--check"], capture_output=True).returncode, 0)
        self.write("b.md", "Changed", "New content")
        self.assertNotEqual(
            subprocess.run(command + ["--check"], capture_output=True).returncode, 0
        )

    def test_no_verification_is_invented(self):
        graph = knowledge.compile_bundle(self.root)
        self.assertNotIn("verified", graph["nodes"][0])
        self.assertNotIn("trust", knowledge.serialise(graph))


if __name__ == "__main__":
    unittest.main()
