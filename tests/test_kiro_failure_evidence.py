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

    def test_run_error_accepts_optional_classifications(self):
        data = {
            "sessionId": "session-1",
            "stage": "backend",
            "message": "Failed",
            "errorType": "ThrottlingException",
            "retryErrorType": "THROTTLING",
        }
        for fields in (data, {**data, "errorType": "X" * 128}):
            with self.subTest(fields=fields):
                stdout = json.dumps({"type": "runError", "data": fields})
                self.assertEqual(classify_failure_evidence(stdout, 0), "run_error")

    def test_malformed_run_error_is_invalid_stream(self):
        required = {"sessionId": None, "stage": "futureStage", "message": "Failed"}
        events = [
            {"type": "runError"},
            *(
                {"type": "runError", "data": data}
                for data in (
                    [],
                    {field: value for field, value in required.items() if field != "sessionId"},
                    {**required, "sessionId": True},
                    {**required, "stage": []},
                    {"sessionId": None, "stage": "futureStage"},
                    {**required, "message": 5},
                    {**required, "errorType": None},
                    {**required, "errorType": "has spaces"},
                    {**required, "retryErrorType": "X" * 129},
                )
            ),
        ]
        for event in events:
            with self.subTest(event=event):
                stdout = json.dumps(event)
                self.assertEqual(classify_failure_evidence(stdout, 0), "invalid_stream")

    def test_run_error_must_be_the_last_line(self):
        line = json.dumps(
            {
                "type": "runError",
                "data": {"sessionId": None, "stage": "prompt", "message": "Failed"},
            }
        )
        progress = json.dumps({"type": "syntheticProgress"})
        self.assertEqual(classify_failure_evidence(f"{progress}\n{line}\n", 0), "run_error")
        for extra_line in ("{", progress, line):
            with self.subTest(extra_line=extra_line):
                stdout = f"{line}\n{extra_line}\n"
                self.assertEqual(classify_failure_evidence(stdout, 0), "invalid_stream")
                self.assertEqual(classify_failure_evidence(stdout, 1), "process_failed")
                self.assertEqual(
                    classify_failure_evidence(stdout, 0, interruption_confirmed=True), "interrupted"
                )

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
