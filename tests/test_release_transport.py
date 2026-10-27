"""Restore immutable release inputs without overwriting current evidence or credentials."""

import io
import json
import stat
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch
from urllib.request import Request

from scripts import release_transport as transport


class ReleaseTransportTests(unittest.TestCase):
    def archive(self, entries):
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w") as archive:
            for name, data in entries:
                archive.writestr(name, data)
        output.seek(0)
        return output

    def test_restore_failed_attempt_state_keeps_current_receipt(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            destination = root / "dist/operational-release"
            destination.mkdir(parents=True)
            (destination / "upstream-plan").write_text("old")
            report = root / "dist/verification/operational-release.json"
            report.parent.mkdir()
            report.write_text("current attempt")
            with self.archive(
                [
                    (transport.PREFIX + "packet.json", json.dumps({"source_revision": "a" * 40})),
                    (transport.PREFIX + "transaction.json", "failed attempt journal"),
                    ("dist/verification/operational-release.json", "old attempt"),
                ]
            ) as archive:
                transport.restore(archive, destination)
            self.assertEqual(
                (destination / "transaction.json").read_text(), "failed attempt journal"
            )
            self.assertFalse((destination / "upstream-plan").exists())
            self.assertEqual(report.read_text(), "current attempt")

    def test_reject_unsafe_names_and_symlinks_preserves_previous(self):
        link = zipfile.ZipInfo(transport.PREFIX + "link")
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for bad in (
            "/absolute",
            "../escape",
            transport.PREFIX + "../escape",
            "dist\\escape",
            "C:/escape",
            link,
        ):
            with self.subTest(name=str(bad)), tempfile.TemporaryDirectory() as directory:
                destination = Path(directory) / "release"
                destination.mkdir()
                (destination / "previous").write_text("retained")
                with self.archive(
                    [(transport.PREFIX + "packet.json", "{}"), (bad, "target")]
                ) as archive:
                    with self.assertRaises(ValueError):
                        transport.restore(archive, destination)
                self.assertEqual((destination / "previous").read_text(), "retained")
                self.assertEqual(
                    sorted(path.name for path in Path(directory).iterdir()), ["release"]
                )

    def test_reject_expansion_member_and_download_limits(self):
        with self.archive([(transport.PREFIX + "packet.json", "{}")]) as data:
            with zipfile.ZipFile(data) as archive, patch.object(transport, "MAX_EXPANDED", 1):
                with self.assertRaises(ValueError):
                    transport.members(archive)
        with self.archive([(transport.PREFIX + "packet.json", "{}")]) as data:
            with zipfile.ZipFile(data) as archive, patch.object(transport, "MAX_ENTRIES", 0):
                with self.assertRaises(ValueError):
                    transport.members(archive)
        with self.assertRaises(ValueError):
            transport.copy_bounded(io.BytesIO(b"too large"), io.BytesIO(), 2)

    def test_reject_missing_packet_and_conflicting_members(self):
        for entries in (
            [("dist/verification/report.json", "ignored")],
            [
                (transport.PREFIX + "packet.json", "{}"),
                (transport.PREFIX + "packet.json/child", "bad"),
            ],
        ):
            with self.subTest(entries=entries), tempfile.TemporaryDirectory() as directory:
                destination = Path(directory) / "release"
                with self.archive(entries) as archive, self.assertRaises((ValueError, OSError)):
                    transport.restore(archive, destination)
                self.assertFalse(destination.exists())

    def test_request_uses_only_current_project_header_token(self):
        environment = {
            "CI_SERVER_URL": "https://gitlab.example",
            "CI_API_V4_URL": "https://gitlab.example/api/v4",
            "CI_PROJECT_ID": "12",
            "OPERATIONAL_RESUME_JOB_ID": "34",
            "CI_JOB_TOKEN": "private-token",
        }
        request = transport.artifact_request(environment)
        self.assertEqual(
            request.full_url, "https://gitlab.example/api/v4/projects/12/jobs/34/artifacts"
        )
        self.assertEqual(request.get_header("Job-token"), "private-token")
        for field, value in (
            ("CI_API_V4_URL", "https://other.example/api/v4"),
            ("OPERATIONAL_RESUME_JOB_ID", "../34"),
            ("CI_SERVER_URL", "http://gitlab.example"),
        ):
            with self.subTest(field=field), self.assertRaises(ValueError):
                transport.artifact_request({**environment, field: value})

    def test_redirect_strips_token_for_cdn_and_rejects_http(self):
        request = Request(
            "https://gitlab.example/api/v4/file", headers={"JOB-TOKEN": "private-token"}
        )
        handler = transport.ArtifactRedirect()
        redirected = handler.redirect_request(
            request, None, 302, "", {}, "https://cdn.example/signed"
        )
        self.assertIsNone(redirected.get_header("Job-token"))
        same = handler.redirect_request(request, None, 302, "", {}, "https://gitlab.example/file")
        self.assertEqual(same.get_header("Job-token"), "private-token")
        with self.assertRaises(ValueError):
            handler.redirect_request(request, None, 302, "", {}, "http://cdn.example/file")

    def test_failure_does_not_print_exception_payload_or_token(self):
        error = io.StringIO()
        with (
            patch.object(
                transport,
                "artifact_request",
                side_effect=RuntimeError("private-token https://signed.url"),
            ),
            redirect_stderr(error),
        ):
            self.assertEqual(transport.main(), 1)
        self.assertNotIn("private-token", error.getvalue())
        self.assertNotIn("signed.url", error.getvalue())


if __name__ == "__main__":
    unittest.main()
