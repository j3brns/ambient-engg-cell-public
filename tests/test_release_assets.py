"""SDK publisher never adopts different asset bytes or repeats ambiguous writes."""

import base64
import hashlib
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

from scripts import release_assets as assets
from scripts import release_cloud as cloud
from scripts.release_changes import Journal


class Missing(Exception):
    response = {"Error": {"Code": "404"}}


class AssetTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.journal = Journal(self.directory, "a" * 64)
        self.s3 = Mock()
        self.data = b"reviewed"
        self.head = {
            "ServerSideEncryption": "AES256",
            "VersionId": "v1",
            "ContentLength": len(self.data),
            "ChecksumSHA256": base64.b64encode(hashlib.sha256(self.data).digest()).decode(),
        }
        self.s3.head_object.return_value = self.head

    def publish(self, data=None, files=None):
        return assets.publish(
            self.s3,
            "bucket",
            "key",
            "123",
            data or self.data,
            self.journal,
            files,
            encryption={"algorithm": "AES256", "key_arn": None, "bucket_key_enabled": False},
            allow_legacy=files is not None,
        )

    def test_new_asset_must_match_frozen_encryption(self):
        self.s3.head_object.side_effect = [
            Missing(),
            {**self.head, "ServerSideEncryption": "aws:kms", "SSEKMSKeyId": "unexpected"},
        ]
        self.s3.put_object.return_value = {"VersionId": "v1"}
        with self.assertRaisesRegex(ValueError, "object encryption"):
            self.publish()
        self.assertFalse(self.journal.entry("asset:key").get("verified", False))

    def test_legacy_aes_zip_can_be_adopted_after_kms_default_change(self):
        files = {"app.py": b"pass"}
        data = assets.zip_bytes(files)
        self.s3.head_object.return_value = {"VersionId": "legacy", "ServerSideEncryption": "AES256"}
        self.s3.get_object.return_value = {"VersionId": "legacy", "Body": io.BytesIO(data)}
        assets.publish(
            self.s3,
            "bucket",
            "key",
            "123",
            data,
            self.journal,
            files,
            encryption={
                "algorithm": "aws:kms",
                "key_arn": "reviewed-key",
                "bucket_key_enabled": True,
            },
            allow_legacy=True,
        )
        self.s3.put_object.assert_not_called()

    def test_application_bucket_drift_blocks_all_uploads(self):
        with patch.object(
            assets, "verify_bucket_encryption", side_effect=ValueError("bucket drift")
        ):
            with self.assertRaisesRegex(ValueError, "bucket drift"):
                assets.prepare(self.directory, {}, {}, lambda _: self.s3, self.journal)
        self.s3.put_object.assert_not_called()

    def test_existing_checksum_reused_without_write(self):
        result = self.publish()
        self.assertEqual(result["version"], "v1")
        self.s3.put_object.assert_not_called()

    def test_intent_before_conditional_write(self):
        self.s3.head_object.side_effect = [Missing(), self.head]

        def put(**kwargs):
            self.assertTrue(self.journal.entry("asset:key")["requested"])
            self.assertEqual(kwargs["IfNoneMatch"], "*")
            self.assertEqual(kwargs["ExpectedBucketOwner"], "123")
            return {"VersionId": "v1"}

        self.s3.put_object.side_effect = put
        self.publish()

    def test_unknown_write_not_repeated(self):
        self.journal.record("asset:key", requested=True)
        self.s3.head_object.side_effect = Missing()
        with self.assertRaisesRegex(RuntimeError, "unknown"):
            self.publish()
        self.s3.put_object.assert_not_called()

    def test_pinned_version_used_on_resume(self):
        self.journal.record("asset:key", version="v1")
        self.publish()
        self.assertEqual(self.s3.head_object.call_args.kwargs["VersionId"], "v1")

    def test_wrong_version_rejected(self):
        self.journal.record("asset:key", version="v2")
        with self.assertRaisesRegex(ValueError, "version changed"):
            self.publish()

    def test_legacy_zip_content_equivalence(self):
        files = {"app.py": b"pass", "nested/data": b"same"}
        old = io.BytesIO()
        with zipfile.ZipFile(old, "w") as archive:
            for name, data in files.items():
                archive.writestr(name, data)
        self.assertNotEqual(old.getvalue(), assets.zip_bytes(files))
        self.assertTrue(assets.equivalent_zip(old.getvalue(), files))
        self.s3.head_object.return_value = {
            "VersionId": "v1",
            "ServerSideEncryption": "AES256",
            "ContentLength": len(old.getvalue()),
        }
        self.s3.get_object.return_value = {"VersionId": "v1", "Body": io.BytesIO(old.getvalue())}
        self.publish(assets.zip_bytes(files), files)
        self.s3.put_object.assert_not_called()

    def test_zip_extra_duplicate_traversal_entries_rejected(self):
        for extra in ("extra", "../escape", "/absolute"):
            output = io.BytesIO()
            with zipfile.ZipFile(output, "w") as archive:
                archive.writestr("app.py", b"pass")
                archive.writestr(extra, b"unexpected")
            self.assertFalse(assets.equivalent_zip(output.getvalue(), {"app.py": b"pass"}))

    def test_different_existing_bytes_rejected(self):
        self.s3.head_object.return_value = {"VersionId": "v1"}
        self.s3.get_object.return_value = {"VersionId": "v1", "Body": io.BytesIO(b"wrong")}
        with self.assertRaisesRegex(ValueError, "differs"):
            self.publish()

    def test_unsealed_source_rejected(self):
        path = self.directory / "source"
        path.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "sealed"):
            assets.sealed_file(self.directory, {"files": {}}, path)

    def test_latest_asset_drift_blocks_apply(self):
        plan = {"change_sets": [{"assets": [{"bucket": "bucket", "key": "key", "version": "old"}]}]}
        with self.assertRaisesRegex(ValueError, "version changed"):
            assets.verify_receipts(plan, "123", lambda _: self.s3)

    def test_template_url_pins_escaped_version(self):
        url = assets.template_url(
            {"bucket": "bucket", "key": "prefix/template.json", "version": "a+b/="}, "us-east-1"
        )
        self.assertTrue(url.endswith("?versionId=a%2Bb%2F%3D"))


class DirectChangeSetTests(unittest.TestCase):
    def test_platform_create_uses_pinned_template_and_exact_execution_role(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            journal = Journal(directory, "a" * 64)
            cfn = Mock()
            entry = {
                "stack_name": "amb-sandbox-MultiAgent",
                "stack_id": "stack",
                "change_set_name": "review",
                "change_type": "UPDATE",
                "template_sha256": "b" * 64,
                "create_client_token": "token",
                "parameters": [{"ParameterKey": "Old", "ParameterValue": "same"}],
                "role_arn": "exact-execution-role",
                "capabilities": ["CAPABILITY_NAMED_IAM"],
                "template_object": {"bucket": "bucket", "key": "template.json", "version": "v1"},
            }

            def create(**kwargs):
                self.assertTrue(journal.entry("prepare:amb-sandbox-MultiAgent")["requested"])
                self.assertNotIn("TemplateBody", kwargs)
                self.assertTrue(kwargs["TemplateURL"].endswith("?versionId=v1"))
                self.assertEqual(kwargs["RoleARN"], "exact-execution-role")
                self.assertEqual(
                    kwargs["Parameters"], [{"ParameterKey": "Old", "UsePreviousValue": True}]
                )
                return {"StackId": "stack", "Id": "change"}

            cfn.create_change_set.side_effect = create
            observed = {"StackId": "stack", "ChangeSetId": "change", "Status": "CREATE_COMPLETE"}
            with (
                patch.object(cloud.cf, "describe_change", return_value=None),
                patch.object(cloud.cf, "wait_prepared", return_value=observed),
                patch.object(
                    cloud.cf,
                    "inspect_change",
                    return_value={"execution_status": "AVAILABLE", "changes": []},
                ),
            ):
                cloud.submit_or_reuse(
                    directory,
                    {"region": "us-east-1"},
                    cfn,
                    entry,
                    {"Resources": {}},
                    {"Resources": {}},
                    journal,
                    Mock(),
                )
            cfn.create_change_set.assert_called_once()
            cfn.execute_change_set.assert_not_called()


class ManifestAssetTests(unittest.TestCase):
    def test_bound_platform_template_only_is_excluded(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            assembly = directory / "inputs" / "assembly"
            assembly.mkdir(parents=True)
            template = "amb-sandbox-MultiAgent.template.json"
            (assembly / template).write_text('{"Resources": {}}')
            (assembly / "other.json").write_text('{"data": "keep"}')
            code = assembly / "asset.code"
            code.mkdir()
            (code / "index.py").write_text("pass")
            account = "619827396949"
            bucket = f"cdk-hnb659fds-assets-{account}-us-east-1"
            entries = {}
            for identity, source, packaging, suffix in (
                (
                    "27552e54b10791636bdadcdcbe038525a97b5a2474854bde2c8e434172d42179",
                    template,
                    "file",
                    "json",
                ),
                ("b" * 64, "asset.code", "zip", "zip"),
                ("c" * 64, "other.json", "file", "json"),
            ):
                entries[identity] = {
                    "source": {"path": source, "packaging": packaging},
                    "destinations": {
                        f"{account}-us-east-1-2c22fdae": {
                            "bucketName": bucket,
                            "objectKey": f"{identity}.{suffix}",
                            "region": "us-east-1",
                            "assumeRoleArn": f"arn:${{AWS::Partition}}:iam::{account}:role/cdk-hnb659fds-file-publishing-role-{account}-us-east-1",
                        }
                    },
                }
            (assembly / "platform.assets.json").write_text(
                json.dumps({"version": "55.0.0", "files": entries, "dockerImages": {}})
            )
            (assembly / "manifest.json").write_text(
                json.dumps(
                    {
                        "version": "55.0.0",
                        "artifacts": {
                            "amb-sandbox-MultiAgent": {
                                "type": "aws:cloudformation:stack",
                                "dependencies": ["platform.assets"],
                            },
                            "platform.assets": {
                                "type": "cdk:asset-manifest",
                                "properties": {"file": "platform.assets.json"},
                            },
                        },
                    }
                )
            )
            packet = {
                "account": account,
                "templates": {"amb-sandbox-MultiAgent": f"inputs/assembly/{template}"},
                "files": {
                    path.relative_to(directory).as_posix(): hashlib.sha256(
                        path.read_bytes()
                    ).hexdigest()
                    for path in assembly.rglob("*")
                    if path.is_file()
                },
            }
            published = list(assets.platform_assets(directory, packet))
            self.assertEqual(
                [item[0]["objectKey"] for item in published],
                ["b" * 64 + ".zip", "c" * 64 + ".json"],
            )
            self.assertTrue(assets.equivalent_zip(published[0][1], {"index.py": b"pass"}))
            self.assertEqual(published[1][1], b'{"data": "keep"}')
            (assembly / template).write_text("changed")
            with self.assertRaisesRegex(ValueError, "sealed"):
                list(assets.platform_assets(directory, packet))
