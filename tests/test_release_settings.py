"""Read-only encryption discovery rejects unreviewed keys and object drift."""

import copy
import unittest
from unittest.mock import Mock

from scripts.release_settings import discover_encryption, runtime_settings, verify_object_encryption
from tests.test_release_packet import ACCOUNT, config

KEY = f"arn:aws:kms:us-east-1:{ACCOUNT}:key/12345678-1234-1234-1234-123456789abc"


class ReleaseEncryptionTests(unittest.TestCase):
    def test_runtime_output_accepts_matching_ref_id_and_rejects_mismatch(self):
        from scripts.release_settings import runtime_output_arn

        runtime_id = "ambient_cell_agent-B1TeTVF2zY"
        outputs = {"AgentRuntimeId": runtime_id, "AgentRuntimeArn": runtime_id}
        arn = runtime_output_arn(outputs, "619827396949", "us-east-1")
        self.assertEqual(
            arn, f"arn:aws:bedrock-agentcore:us-east-1:619827396949:runtime/{runtime_id}"
        )
        outputs["AgentRuntimeArn"] = "other-ABCDEFGHIJ"
        with self.assertRaises(ValueError):
            runtime_output_arn(outputs, "619827396949", "us-east-1")

    def setUp(self):
        self.s3, self.kms = Mock(), Mock()
        self.clients = {"s3": self.s3, "kms": self.kms}.__getitem__
        self.rule = {"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "aws:kms"}}
        self.s3.get_bucket_encryption.return_value = {
            "ServerSideEncryptionConfiguration": {"Rules": [self.rule]}
        }
        self.kms.describe_key.return_value = {
            "KeyMetadata": {
                "Arn": KEY,
                "KeyId": KEY.rsplit("/", 1)[-1],
                "KeyManager": "AWS",
                "KeyUsage": "ENCRYPT_DECRYPT",
                "KeyState": "Enabled",
            }
        }

    def test_default_kms_alias_is_resolved_and_bucket_key_defaults_false(self):
        actual = discover_encryption("fixed-bootstrap", config(), self.clients)
        self.assertEqual(
            actual,
            {
                "algorithm": "aws:kms",
                "key_arn": KEY,
                "key_manager": "AWS",
                "bucket_key_enabled": False,
            },
        )
        self.kms.describe_key.assert_called_once_with(KeyId="alias/aws/s3")
        self.s3.get_bucket_encryption.assert_called_once_with(
            Bucket="fixed-bootstrap", ExpectedBucketOwner=ACCOUNT
        )
        desired = runtime_settings(
            config(), {"code_encryption": actual, "signal_bucket": "signals"}
        )
        self.assertEqual(desired["code_kms_key_arn"], KEY)
        self.assertFalse(desired["code_bucket_key_enabled"])
        self.rule["BucketKeyEnabled"] = True
        self.assertTrue(
            discover_encryption("fixed-bootstrap", config(), self.clients)["bucket_key_enabled"]
        )

    def test_aes_does_not_read_kms(self):
        self.rule["ApplyServerSideEncryptionByDefault"] = {"SSEAlgorithm": "AES256"}
        actual = discover_encryption("fixed-bootstrap", config(), self.clients)
        self.assertIsNone(actual["key_arn"])
        self.kms.describe_key.assert_not_called()
        verify_object_encryption({"ServerSideEncryption": "AES256"}, actual)

    def test_unreviewed_key_and_object_drift_fail_closed(self):
        good = copy.deepcopy(self.kms.describe_key.return_value)
        for field, value in (
            ("Arn", KEY.replace(ACCOUNT, "222222222222")),
            ("KeyManager", "CUSTOMER"),
            ("KeyState", "Disabled"),
        ):
            self.kms.describe_key.return_value = copy.deepcopy(good)
            self.kms.describe_key.return_value["KeyMetadata"][field] = value
            with self.assertRaises(ValueError):
                discover_encryption("fixed-bootstrap", config(), self.clients)
        self.kms.describe_key.return_value = good
        expected = discover_encryption("fixed-bootstrap", config(), self.clients)
        head = {"ServerSideEncryption": "aws:kms", "SSEKMSKeyId": KEY}
        verify_object_encryption(head, expected)
        for field, value in (
            ("ServerSideEncryption", "AES256"),
            ("SSEKMSKeyId", "wrong"),
            ("BucketKeyEnabled", True),
        ):
            with self.assertRaises(ValueError):
                verify_object_encryption({**head, field: value}, expected)
        self.rule["ApplyServerSideEncryptionByDefault"]["KMSMasterKeyID"] = "alias/other"
        with self.assertRaises(ValueError):
            discover_encryption("fixed-bootstrap", config(), self.clients)
