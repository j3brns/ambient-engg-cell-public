"""Offline version-pinned runtime publishing and uncertain-request recovery tests."""

import base64
import copy
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from scripts.release_changes import Journal
from scripts.release_runtime import upload_runtime


class MissingObject(Exception):
    response = {"Error": {"Code": "NoSuchKey"}}


class RuntimeUploadTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.data = b"reviewed runtime package bytes"
        (self.root / "runtime.zip").write_bytes(self.data)
        self.sha = hashlib.sha256(self.data).hexdigest()
        self.checksum = base64.b64encode(bytes.fromhex(self.sha)).decode()
        self.packet = {
            "account": "619827396949",
            "config": {"account": "619827396949", "region": "us-east-1"},
            "runtime": {
                "code_encryption": {
                    "algorithm": "AES256",
                    "key_arn": None,
                    "key_manager": None,
                    "bucket_key_enabled": False,
                },
                "package": "runtime.zip",
                "zip_sha256": self.sha,
                "code_bucket": "reviewed-assets",
                "code_key": f"runtime/{self.sha}.zip",
            },
        }
        self.head = {
            "ServerSideEncryption": "AES256",
            "VersionId": "immutable-version",
            "ChecksumSHA256": self.checksum,
            "Metadata": {"sha256": self.sha},
            "ContentLength": len(self.data),
        }
        self.s3 = Mock()
        self.s3.get_bucket_encryption.return_value = {
            "ServerSideEncryptionConfiguration": {
                "Rules": [{"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}]
            }
        }
        self.s3.get_bucket_versioning.return_value = {"Status": "Enabled"}
        self.s3.head_object.return_value = self.head
        self.s3.put_object.return_value = {"VersionId": "immutable-version"}
        self.clients = Mock(return_value=self.s3)
        self.journal = Journal(self.root, "packet-hash")
        self.report = Mock()

    def use_kms(self, default_key=None):
        arn = "arn:aws:kms:us-east-1:619827396949:key/12345678-1234-1234-1234-123456789abc"
        expected = {
            "algorithm": "aws:kms",
            "key_arn": arn,
            "key_manager": "AWS",
            "bucket_key_enabled": True,
        }
        self.packet["runtime"]["code_encryption"] = expected
        default = {"SSEAlgorithm": "aws:kms"}
        if default_key is not None:
            default["KMSMasterKeyID"] = default_key
        self.s3.get_bucket_encryption.return_value = {
            "ServerSideEncryptionConfiguration": {
                "Rules": [{"ApplyServerSideEncryptionByDefault": default, "BucketKeyEnabled": True}]
            }
        }
        self.s3.describe_key.return_value = {
            "KeyMetadata": {
                "Arn": arn,
                "KeyId": arn.rsplit("/", 1)[-1],
                "KeyState": "Enabled",
                "KeyUsage": "ENCRYPT_DECRYPT",
                "KeyManager": "AWS",
            }
        }
        self.head.update(ServerSideEncryption="aws:kms", SSEKMSKeyId=arn, BucketKeyEnabled=True)

    def test_aws_managed_default_key_discovered_and_verified(self):
        for key in (None, "alias/aws/s3"):
            self.use_kms(key)
            self.upload()
        self.s3.describe_key.assert_called_with(KeyId="alias/aws/s3")
        self.s3.put_object.assert_not_called()

    def test_runtime_object_wrong_kms_key_rejected(self):
        self.use_kms()
        self.head["SSEKMSKeyId"] = "wrong-key"
        with self.assertRaisesRegex(ValueError, "object encryption"):
            self.upload()
        self.assertFalse(self.journal.entry("upload").get("verified", False))

    def test_runtime_object_bucket_key_setting_rejected(self):
        self.use_kms()
        self.head["BucketKeyEnabled"] = False
        with self.assertRaisesRegex(ValueError, "object encryption"):
            self.upload()

    def test_bucket_encryption_drift_blocks_upload(self):
        self.use_kms()
        self.packet["runtime"]["code_encryption"]["bucket_key_enabled"] = False
        with self.assertRaisesRegex(ValueError, "changed since preparation"):
            self.upload()
        self.s3.put_object.assert_not_called()
        self.s3.head_object.assert_not_called()

    def upload(self):
        return upload_runtime(self.root, self.packet, self.clients, self.journal, self.report)

    def test_matching_existing_version_is_reused_without_upload(self):
        result = self.upload()
        self.assertEqual(result["code_version"], "immutable-version")
        self.assertEqual(result["zip_sha256"], self.sha)
        self.s3.put_object.assert_not_called()
        self.s3.head_object.assert_called_once_with(
            Bucket="reviewed-assets",
            Key=self.packet["runtime"]["code_key"],
            ExpectedBucketOwner="619827396949",
            ChecksumMode="ENABLED",
        )
        self.assertTrue(Journal(self.root, "packet-hash").entry("upload")["verified"])

    def test_retained_version_is_requested_even_if_latest_object_changed(self):
        self.journal.record("upload", version="immutable-version")
        self.assertEqual(self.upload()["code_version"], "immutable-version")
        self.assertEqual(self.s3.head_object.call_args.kwargs["VersionId"], "immutable-version")
        self.s3.put_object.assert_not_called()

    def test_upload_persists_intent_before_effect_and_pins_returned_version(self):
        self.s3.head_object.side_effect = [MissingObject(), self.head]

        def put(**kwargs):
            retained = Journal(self.root, "packet-hash").entry("upload")
            self.assertEqual(
                retained,
                {
                    "requested": True,
                    "bucket": "reviewed-assets",
                    "key": self.packet["runtime"]["code_key"],
                    "checksum": self.checksum,
                },
            )
            self.assertEqual(kwargs["Body"].read(), self.data)
            self.assertEqual(kwargs["IfNoneMatch"], "*")
            self.assertEqual(kwargs["ChecksumSHA256"], self.checksum)
            self.assertEqual(kwargs["Metadata"], {"sha256": self.sha})
            self.assertEqual(kwargs["ContentLength"], len(self.data))
            self.assertEqual(kwargs["ExpectedBucketOwner"], "619827396949")
            return {"VersionId": "immutable-version"}

        self.s3.put_object.side_effect = put
        self.upload()
        self.report.checkpoint.assert_called_once_with("upload_runtime_code")
        self.assertEqual(self.s3.head_object.call_args.kwargs["VersionId"], "immutable-version")

    def test_missing_retained_version_or_unknown_request_never_reuploads(self):
        for retained in ({"requested": True}, {"version": "deleted-version"}):
            with self.subTest(retained=retained):
                self.journal.data["operations"]["upload"] = retained
                self.s3.head_object.side_effect = MissingObject()
                with self.assertRaises(RuntimeError):
                    self.upload()
                self.s3.put_object.assert_not_called()

    def test_lost_upload_response_leaves_durable_intent_and_blocks_blind_retry(self):
        self.s3.head_object.side_effect = MissingObject()
        self.s3.put_object.side_effect = TimeoutError("simulated lost response")
        with self.assertRaises(TimeoutError):
            self.upload()
        self.journal = Journal(self.root, "packet-hash")
        self.assertTrue(self.journal.entry("upload")["requested"])
        with self.assertRaises(RuntimeError):
            self.upload()
        self.assertEqual(self.s3.put_object.call_count, 1)

    def test_unknown_upload_can_recover_matching_head_without_repeating_effect(self):
        self.journal.record("upload", requested=True)
        self.assertEqual(self.upload()["code_version"], "immutable-version")
        self.s3.put_object.assert_not_called()

    def test_checksum_metadata_size_and_immutable_version_are_mandatory(self):
        for key, value in (
            ("ChecksumSHA256", None),
            ("ChecksumSHA256", "other"),
            ("Metadata", {}),
            ("ContentLength", len(self.data) + 1),
            ("VersionId", None),
            ("VersionId", "null"),
        ):
            with self.subTest(key=key, value=value):
                self.s3.head_object.return_value = {**self.head, key: value}
                with self.assertRaises(ValueError):
                    self.upload()
                self.s3.put_object.assert_not_called()

    def test_upload_without_immutable_version_cannot_be_retried(self):
        self.s3.head_object.side_effect = MissingObject()
        self.s3.put_object.return_value = {"VersionId": "null"}
        with self.assertRaises(RuntimeError):
            self.upload()
        with self.assertRaises(RuntimeError):
            self.upload()
        self.assertEqual(self.s3.put_object.call_count, 1)

    def test_tampered_local_package_fails_before_any_cloud_read(self):
        (self.root / "runtime.zip").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.upload()
        self.clients.assert_not_called()

    def test_disabled_bucket_versioning_stops_before_head_or_put(self):
        self.s3.get_bucket_versioning.return_value = {"Status": "Suspended"}
        with self.assertRaises(ValueError):
            self.upload()
        self.s3.head_object.assert_not_called()
        self.s3.put_object.assert_not_called()

    def test_journal_target_and_checksum_drift_fail_before_head(self):
        for key in ("bucket", "key", "checksum"):
            with self.subTest(key=key):
                self.journal.data["operations"]["upload"] = {key: "different"}
                with self.assertRaises(ValueError):
                    self.upload()
                self.s3.head_object.assert_not_called()

    def test_diagnostic_read_failure_does_not_trigger_upload(self):
        self.s3.head_object.side_effect = PermissionError("simulated denied head")
        with self.assertRaises(PermissionError):
            self.upload()
        self.s3.put_object.assert_not_called()
        self.assertEqual(self.journal.entry("upload"), {})

    def test_version_response_must_match_requested_retained_version(self):
        self.journal.record("upload", version="reviewed-old-version")
        self.s3.head_object.return_value = copy.deepcopy(self.head)
        with self.assertRaises(ValueError):
            self.upload()
        self.s3.put_object.assert_not_called()


if __name__ == "__main__":
    unittest.main()
