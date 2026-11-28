import json
import unittest

from scripts.kiro_failure_evidence import classify_failure_evidence


class KiroFailureEvidenceTests(unittest.TestCase):
    def test_run_error_is_failure_even_with_zero_exit_and_unknown_stage(self):
        line = json.dumps(
            {
                "type": "runError",
                "data": {"sessionId": None, "stage": "futureStage", "message": "Failed"},
            }
        )
        self.assertEqual(classify_failure_evidence(line + "\n", 0), "run_error")

    def test_confirmed_interruption_needs_no_guessed_wire_event(self):
        self.assertEqual(
            classify_failure_evidence("", 0, interruption_confirmed=True), "interrupted"
        )

    def test_process_failure_takes_precedence_over_partial_stdout(self):
        for exit_code, evidence in (
            (1, "process_failed"),
            (3, "required_mcp_failed"),
            (4, "agent_or_mode_unavailable"),
        ):
            with self.subTest(exit_code=exit_code):
                self.assertEqual(classify_failure_evidence('{"type":', exit_code), evidence)

    def test_malformed_or_truncated_stream_has_distinct_evidence(self):
        for stdout in ("not JSON", '["not an event"]', "{}\n", '{"type":'):
            with self.subTest(stdout=stdout):
                self.assertEqual(classify_failure_evidence(stdout, 0), "invalid_stream")

    def test_zero_exit_and_unrecognised_output_are_inconclusive(self):
        for stdout in ("", '{"type":"syntheticProgress"}\r\n'):
            with self.subTest(stdout=stdout):
                self.assertEqual(classify_failure_evidence(stdout, 0), "missing_terminal_evidence")
