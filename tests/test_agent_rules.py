"""Guard the agent-rule shape; semantic quality requires independent review."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class AgentRuleQualityTests(unittest.TestCase):
    def test_rules_stay_small_and_purpose_led(self):
        text = (ROOT / "AGENTS.md").read_text()
        self.assertLessEqual(len(text.split()), 700, "Link detail instead of growing rules")
        sections = re.split(r"^## ", text, flags=re.MULTILINE)[1:]
        self.assertGreaterEqual(len(sections), 1)
        self.assertLessEqual(len(sections), 8)
        self.assertTrue(sections[0].startswith("Founding rule:"))
        for section in sections:
            with self.subTest(section=section.splitlines()[0]):
                self.assertEqual(len(re.findall(r"^Why: ", section, re.MULTILINE)), 1)
                self.assertLessEqual(len(section.split()), 150)
                body = section.split("\n\n", 2)
                self.assertEqual(len(body), 3, "Provide reason and actionable instruction")
                self.assertTrue(body[2].strip())
        self.assertNotIn("| ---", text, "Move explanatory tables to supporting docs")

    def test_claude_imports_the_single_rule_source(self):
        self.assertEqual((ROOT / "CLAUDE.md").read_text().strip(), "@AGENTS.md")

    def test_local_rule_references_exist(self):
        text = (ROOT / "AGENTS.md").read_text()
        references = re.findall(r"\b(?:docs/|knowledge/)[A-Za-z0-9_./-]+\.md\b", text)
        self.assertTrue(references)
        for reference in references:
            with self.subTest(reference=reference):
                self.assertTrue((ROOT / reference).is_file())


if __name__ == "__main__":
    unittest.main()
