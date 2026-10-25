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
