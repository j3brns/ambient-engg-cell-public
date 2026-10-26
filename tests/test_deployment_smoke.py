"""Offline acceptance and failure boundaries for deployed HTTP checks."""

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "deployment", Path(__file__).parents[1] / "scripts/check_deployment.py"
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
OUTPUTS = {
    "UserInterfaceDomainName": "https://example.cloudfront.net",
    "MultiAgentApiEndpoint": "https://example.execute-api.us-east-1.amazonaws.com/prod/",
}


class DeploymentTests(unittest.TestCase):
    def request(self, url, token=""):
        if url.endswith(".net/"):
            return 200, "text/html", b'<div id="root"></div><script src="/assets/app.js"></script>'
        if "/assets/" in url:
            return 200, "application/javascript", b"console.log('ok')"
        return (
            (
                200,
                "application/json",
                json.dumps({"agents": [], "jobs": [], "threads": []}).encode(),
            )
            if token
            else (401, "", b"")
        )

    def test_authenticated_success(self):
        results = module.smoke(OUTPUTS, "temporary-token", self.request)
        self.assertTrue(all(item.get("passed") for item in results))
        self.assertNotIn("temporary-token", json.dumps(results))

    def test_missing_session_is_explicitly_incomplete(self):
        results = module.smoke(OUTPUTS, "", self.request)
        self.assertEqual(sum(item.get("skipped", False) for item in results), 3)
        self.assertFalse(all(item.get("passed", False) for item in results))

    def test_public_api_fails(self):
        def public(url, token=""):
            return self.request(url, "token")

        results = module.smoke(OUTPUTS, "token", public)
        self.assertFalse(all(item.get("passed") for item in results))

    def test_spa_fallback_for_asset_fails(self):
        def fallback(url, token=""):
            if "/assets/" in url:
                return 200, "text/html", b"fallback"
            return self.request(url, token)

        self.assertFalse(all(item.get("passed") for item in module.smoke(OUTPUTS, "t", fallback)))

    def test_untrusted_endpoints_rejected(self):
        for url in (
            "http://example.cloudfront.net",
            "https://example.cloudfront.net.evil.test",
            "https://user@example.cloudfront.net",
            "https://example.cloudfront.net?token=x",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                module.endpoint(url, ".cloudfront.net")

    def test_wrong_success_envelope_fails(self):
        def wrong(url, token=""):
            return (200, "application/json", b'{"error":"failed"}') if token else self.request(url)

        results = module.smoke(OUTPUTS, "t", wrong)
        self.assertFalse(all(item.get("passed") for item in results))

    def test_unrelated_aws_endpoint_never_receives_token(self):
        outputs = {**OUTPUTS, "MultiAgentApiEndpoint": "https://s3.amazonaws.com/bucket"}
        with self.assertRaises(ValueError):
            module.smoke(outputs, "t", lambda *args: self.fail("Unexpected request"))

    def test_late_failure_preserves_observations(self):
        results = []

        def broken(url, token=""):
            if url.endswith("/jobs"):
                raise OSError("network down")
            return self.request(url, token)

        with self.assertRaises(OSError):
            module.smoke(OUTPUTS, "t", broken, results)
        self.assertTrue(results)
        self.assertTrue(any(item["check"] == "authenticated-agents" for item in results))

    def test_aws_failure_writes_failed_report(self):
        with tempfile.TemporaryDirectory() as folder:
            report = Path(folder) / "report.json"
            with patch.object(sys, "argv", ["check", "--revision", "abc", "--report", str(report)]):
                with patch.object(module, "aws", side_effect=RuntimeError("private diagnostic")):
                    self.assertEqual(module.main(), 1)
            result = report.read_text()
            self.assertFalse(json.loads(result)["accepted"])
            self.assertNotIn("private diagnostic", result)

    def test_bad_authenticated_json_raises(self):
        def malformed(url, token=""):
            return (200, "application/json", b"invalid") if token else self.request(url)

        with self.assertRaises(ValueError):
            module.smoke(OUTPUTS, "t", malformed)

    def run_mode(self, mode, *, token=False, request=None):
        with tempfile.TemporaryDirectory() as folder:
            report = Path(folder) / "report.json"
            argv = ["check", "--mode", mode, "--revision", "abc", "--report", str(report)]
            if token:
                token_file = Path(folder) / "token"
                token_file.write_text("temporary-token")
                argv += ["--token-file", str(token_file)]
            stack = {
                "Stacks": [
                    {
                        "StackStatus": "CREATE_COMPLETE",
                        "Outputs": [
                            {"OutputKey": key, "OutputValue": value}
                            for key, value in OUTPUTS.items()
                        ],
                    }
                ]
            }
            original = module.smoke

            def run(outputs, session, results):
                return original(outputs, session, request or self.request, results)

            with (
                patch.object(sys, "argv", argv),
                patch.dict("os.environ", {"AWS_ACCOUNT_ID": "123456789012"}),
                patch.object(module, "aws", side_effect=[{"Account": "123456789012"}, stack]),
                patch.object(module, "smoke", side_effect=run),
            ):
                code = module.main()
            return code, json.loads(report.read_text())

    def test_basic_accepts_required_checks_without_claiming_authentication(self):
        code, report = self.run_mode("basic")
        self.assertEqual(code, 0)
        self.assertTrue(report["accepted"])
        self.assertFalse(report["authenticated_complete"])
        self.assertEqual(sum(item.get("skipped", False) for item in report["checks"]), 3)

    def test_authenticated_requires_token(self):
        code, report = self.run_mode("authenticated")
        self.assertEqual(code, 1)
        self.assertFalse(report["accepted"])

    def test_authenticated_success_is_complete(self):
        code, report = self.run_mode("authenticated", token=True)
        self.assertEqual(code, 0)
        self.assertTrue(report["authenticated_complete"])
        self.assertNotIn("temporary-token", json.dumps(report))

    def test_basic_does_not_accept_tokens(self):
        code, report = self.run_mode("basic", token=True)
        self.assertEqual(code, 1)
        self.assertFalse(report["accepted"])

    def test_basic_public_api_still_fails(self):
        code, report = self.run_mode("basic", request=lambda url, token="": self.request(url, "t"))
        self.assertEqual(code, 1)
        self.assertFalse(report["accepted"])

    def test_authenticated_rejection_still_fails(self):
        def rejected(url, token=""):
            return (401, "", b"") if token else self.request(url)

        code, report = self.run_mode("authenticated", token=True, request=rejected)
        self.assertEqual(code, 1)
        self.assertFalse(report["authenticated_complete"])
