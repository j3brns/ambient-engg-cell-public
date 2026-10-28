"""Source-bound release packets reject tampering before cloud planning."""

import hashlib
import json
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

from scripts import release_packet as packet
from scripts import release_prepare as prepare
from tests.test_agent_features_review import (
    ACCOUNT,
    BOUNDARY,
    CALLERS,
    DELEGATED,
    REVISION,
    ROOT,
    RUNTIME,
    write_assembly,
)


class AwsError(Exception):
    def __init__(self, code, message=""):
        self.response = {"Error": {"Code": code, "Message": message}}


def config():
    data = json.loads((ROOT / "config/operational-release.example.json").read_text())
    data.update(
        application_boundary_arn=BOUNDARY,
        deploy_role_arn=DELEGATED["assumeRoleArn"],
        execution_role_arn=DELEGATED["cloudFormationExecutionRoleArn"],
        runtime_name="ambient_agent",
    )
    return data


def runtime_fixture(directory, revision, settings, snapshots):
    output = directory / "inputs/runtime-package"
    output.mkdir(parents=True)
    files = {"app.py": b"# fixture\n", "agent/config.yaml": b"# fixture configuration\n"}
    with zipfile.ZipFile(output / "runtime.zip", "w") as archive:
        for name, content in files.items():
            archive.writestr(zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0)), content)
    digest = packet.digest(output / "runtime.zip")
    review = {
        "source_revision": revision,
        "runtime": "PYTHON_3_13",
        "architecture": "arm64",
        "model_id": settings["model_id"],
        "guardrail_arn": f"arn:aws:bedrock:us-east-1:{ACCOUNT}:guardrail/{settings['guardrail_id']}",
        "guardrail_version": "1",
        "max_output_tokens": 512,
        "max_iterations": 3,
        "tools": ["human_input", "s3_list", "s3_reader", "text_inspection"],
        "uploaded": False,
        "zip_sha256": digest,
        "files": {name: hashlib.sha256(value).hexdigest() for name, value in files.items()},
    }
    (output / "review.json").write_bytes(packet.canonical(review))
    return {
        "package": "inputs/runtime-package/runtime.zip",
        "review": "inputs/runtime-package/review.json",
        "zip_sha256": digest,
        "code_bucket": f"cdk-hnb659fds-assets-{ACCOUNT}-us-east-1",
        "code_key": f"operational-runtime/{digest}.zip",
        "signal_bucket": "amb-sandbox-signal-fixture",
    }


def application_fixture(directory, config, runtime):
    output = directory / "inputs/assembly"
    output.mkdir()
    write_assembly(output)
    return output


class ReleasePacketTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        from tests.test_release_admin import CloudFixture

        self.cloud = CloudFixture(self.root)
        from scripts import release_settings
        from tests.test_release_ci_admin import source_settings

        source = patch.object(
            release_settings, "commissioning_settings", return_value=source_settings(ACCOUNT)
        )
        source.start()
        self.addCleanup(source.stop)
        self.cloud.package_path = self.root / "sample/inputs/runtime-package/runtime.zip"
        self.report = Mock()

        def authorization(directory, name, resources, config, clients):
            relative = f"inputs/snapshots/{name}-authorization.json"
            prepare.write_json(
                directory / relative,
                self.cloud.admin_auth
                if name == packet.ADMIN_STACK
                else {"schema": 1, "account": ACCOUNT, "roles": {}, "policies": {}},
            )
            return relative

        self.authorizations = patch.object(
            prepare, "write_authorization", side_effect=authorization
        )
        self.authorizations.start()
        self.addCleanup(self.authorizations.stop)

    def prepare(self, stage="runtime", **kwargs):
        directory = self.root / "packet"
        with (
            patch.object(packet, "require_source"),
            patch.object(prepare, "runtime_package", side_effect=runtime_fixture),
            patch.object(prepare, "build_application", side_effect=application_fixture),
            patch.object(prepare, "verify_runtime_template"),
        ):
            result = packet.prepare(
                directory,
                REVISION,
                kwargs.get("config", config()),
                stage,
                self.cloud.client,
                self.report,
            )
        return directory, result

    def test_runtime_packet_reuses_snapshot_source_and_immutable_inventory(self):
        self.cloud.runtime_present = False
        directory, result = self.prepare()
        approved = packet.digest(directory / "packet.json")
        self.assertEqual(packet.verify_packet(directory, REVISION, approved, "runtime"), result)
        self.assertNotIn(packet.RUNTIME_STACK, result["snapshots"])
        self.assertTrue(result["runtime_identity_service_role_present"])
        self.assertIn(packet.ADMIN_STACK, result["snapshots"])
        self.assertEqual(result["schema"], 3)
        self.assertEqual(
            result["snapshots"]["amb-sandbox"]["parameters"][0]["ParameterValue"], "original"
        )
        (directory / "plan.json").write_text("mutable result")
        (directory / "report.json").write_text("mutable result")
        packet.verify_packet(directory, REVISION, approved, "runtime")
        (directory / result["runtime"]["package"]).write_bytes(b"tampered")
        with self.assertRaises(ValueError):
            packet.verify_packet(directory, REVISION, approved, "runtime")

    def test_existing_runtime_snapshot_is_retained(self):
        self.cloud.resource_rows[packet.RUNTIME_STACK].append(
            {"ResourceStatus": "DELETE_COMPLETE", "ResourceType": "AWS::IAM::Role"}
        )
        directory, result = self.prepare()
        snapshot = result["snapshots"][packet.RUNTIME_STACK]
        self.assertEqual([r["logical_id"] for r in snapshot["resources"]], ["Runtime"])
        prepare.write_json(directory / snapshot["authorization"], {"roles": {}, "policies": {}})
        with self.assertRaisesRegex(ValueError, "Malformed authorization snapshot"):
            packet.check_snapshot(directory, packet.RUNTIME_STACK, snapshot, ACCOUNT)

    def test_endpoint_identity_is_bound_to_default_runtime(self):
        snapshot = {"outputs": {"AgentRuntimeArn": RUNTIME}}
        inputs = {"snapshots": {packet.RUNTIME_STACK: snapshot}}
        for key in self.cloud.get_agent_runtime_endpoint():
            endpoint = self.cloud.get_agent_runtime_endpoint()
            endpoint[key] = "wrong"
            with patch.object(self.cloud, "get_agent_runtime_endpoint", return_value=endpoint):
                with self.assertRaises(ValueError):
                    prepare.ready_runtime(config(), inputs, self.cloud.client)

    def test_application_rejects_runtime_without_mmdsv2(self):
        snapshot = {"outputs": {"AgentRuntimeArn": RUNTIME}}
        inputs = {"snapshots": {packet.RUNTIME_STACK: snapshot}}
        current = self.cloud.get_agent_runtime("ambient_agent-abcdefghij")
        current["metadataConfiguration"] = {"requireMMDSV2": False}
        with patch.object(self.cloud, "get_agent_runtime", return_value=current):
            with self.assertRaisesRegex(ValueError, "must be READY"):
                prepare.ready_runtime(config(), inputs, self.cloud.client)

    def test_application_requires_explicit_platform_v1(self):
        snapshot = {"outputs": {"AgentRuntimeArn": RUNTIME}}
        inputs = {"snapshots": {packet.RUNTIME_STACK: snapshot}}
        original = self.cloud.get_agent_runtime("ambient_agent-abcdefghij")
        for platform in (None, "V2"):
            current = dict(original)
            if platform is None:
                current.pop("platformVersion")
            else:
                current["platformVersion"] = platform
            with (
                self.subTest(platform=platform),
                patch.object(self.cloud, "get_agent_runtime", return_value=current),
            ):
                with self.assertRaisesRegex(ValueError, "must be READY"):
                    prepare.ready_runtime(config(), inputs, self.cloud.client)

    def test_application_discovers_actual_runtime_role_ids_and_preserves_base(self):
        directory, result = self.prepare("application")
        self.assertEqual(result["runtime"]["arn"], RUNTIME)
        self.assertEqual(result["runtime"]["callers"], CALLERS)
        self.assertEqual(set(result["runtime"]["caller_role_ids"]), set(CALLERS))
        self.assertEqual(result["runtime"]["code_version"], "version1")
        before = json.loads(
            (directory / result["snapshots"]["amb-sandbox"]["template"]).read_text()
        )
        after = json.loads((directory / result["templates"]["amb-sandbox"]).read_text())
        self.assertEqual(before, after)
        packet.verify_packet(
            directory, REVISION, packet.digest(directory / "packet.json"), "application"
        )

    def test_old_packets_missing_admin_and_uncommissioned_slr_are_rejected(self):
        import copy

        directory, original = self.prepare()
        for change in (
            lambda value: value.update(schema=1),
            lambda value: value["snapshots"].pop(packet.ADMIN_STACK),
            lambda value: value.update(runtime_identity_service_role_present=False),
        ):
            changed = copy.deepcopy(original)
            change(changed)
            prepare.write_json(directory / "packet.json", changed)
            with self.assertRaises(ValueError):
                packet.verify_packet(
                    directory, REVISION, packet.digest(directory / "packet.json"), "runtime"
                )

    def test_cross_mode_or_replaced_sso_identity_cannot_reuse_a_resealed_packet(self):
        import copy

        directory, original = self.prepare()
        self.assertEqual(original["authority"]["authority_mode"], "local-sso")
        for change in (
            lambda value: value.update(schema=2),
            lambda value: value.pop("authority"),
            lambda value: value["authority"].update(authority_mode="github-oidc"),
            lambda value: value["authority"].update(source_role_id="AROAREPLACED"),
            lambda value: value["authority"].update(
                source_role_arn="arn:aws:iam::222222222222:role/foreign"
            ),
            lambda value: value["authority"].update(profile="ambient-admin"),
        ):
            with self.subTest(change=change):
                modified = copy.deepcopy(original)
                change(modified)
                prepare.write_json(directory / "packet.json", modified)
                with self.assertRaises(ValueError):
                    packet.verify_packet(
                        directory, REVISION, packet.digest(directory / "packet.json"), "runtime"
                    )

    def test_previous_authority_mode_fails_preparation_before_cloud_reads(self):
        from scripts import release_settings
        from tests.test_release_ci_admin import source_settings

        source = source_settings(ACCOUNT)
        source["authority_mode"] = "github-oidc"
        with (
            patch.object(release_settings, "commissioning_settings", return_value=source),
            patch.object(packet, "require_source"),
        ):
            with self.assertRaisesRegex(ValueError, "local SSO authority"):
                packet.prepare(
                    self.root / "old-mode",
                    REVISION,
                    config(),
                    "runtime",
                    self.cloud.client,
                    self.report,
                )
        self.assertEqual(self.cloud.calls, [])

    def test_admin_review_is_bound_but_never_grants_routine_boundary_authority(self):
        directory, value = self.prepare("application")
        path = directory / "inputs/admin-review.json"
        review = json.loads(path.read_text())
        self.assertTrue(review["admin_required"])
        self.assertEqual(review["action"], "admin_boundary_update")
        review["admin_required"] = False
        prepare.write_json(path, review)
        value["files"] = packet.inventory(directory)
        prepare.write_json(directory / "packet.json", value)
        with self.assertRaisesRegex(ValueError, "Admin boundary review"):
            packet.verify_packet(
                directory, REVISION, packet.digest(directory / "packet.json"), "application"
            )

    def test_wrong_stage_source_digest_and_packet_bytes_rejected(self):
        directory, _ = self.prepare()
        approved = packet.digest(directory / "packet.json")
        for revision, digest, stage in (
            ("b" * 40, approved, "runtime"),
            (REVISION, "0" * 64, "runtime"),
            (REVISION, approved, "application"),
        ):
            with self.subTest(stage=stage), self.assertRaises(ValueError):
                packet.verify_packet(directory, revision, digest, stage)
        (directory / "packet.json").write_text("{}")
        with self.assertRaises(ValueError):
            packet.verify_packet(directory, REVISION, approved, "runtime")

    def test_extra_inputs_and_symlinks_rejected(self):
        directory, result = self.prepare()
        approved = packet.digest(directory / "packet.json")
        extra = directory / "inputs/unreviewed.txt"
        extra.write_text("unreviewed")
        with self.assertRaises(ValueError):
            packet.verify_packet(directory, REVISION, approved, "runtime")
        extra.unlink()
        source = directory / result["runtime"]["package"]
        source.rename(self.root / "outside.zip")
        source.symlink_to(self.root / "outside.zip")
        with self.assertRaises(ValueError):
            packet.verify_packet(directory, REVISION, approved, "runtime")
        link = self.root / "linked"
        link.symlink_to(directory, target_is_directory=True)
        with self.assertRaises(ValueError):
            packet.verify_packet(link, REVISION, approved, "runtime")

    def test_config_rejects_credentials_and_unknown_nested_fields(self):
        cases = [
            lambda c: c.update(AWS_SECRET_ACCESS_KEY="secret"),
            lambda c: c["application_config"].update(environment_variables={"TOKEN": "secret"}),
            lambda c: c["application_config"]["monitoring"].update(password="secret"),
            lambda c: c["application_config"]["cognito"].update(token="secret"),
            lambda c: c.update(region="us-west-2"),
            lambda c: c.update(model_id="us.anthropic.claude"),
            lambda c: c.update(account="*"),
        ]
        for mutate in cases:
            with self.subTest(mutate=mutate):
                value = config()
                mutate(value)
                with self.assertRaises(ValueError):
                    packet.prepare(
                        self.root / "bad",
                        REVISION,
                        value,
                        "runtime",
                        self.cloud.client,
                        self.report,
                    )
                self.assertEqual(self.cloud.calls, [])
        packet.validate_config(
            json.loads((ROOT / "config/operational-release.example.json").read_text())
        )

    def test_runtime_not_ready_and_object_mismatch_fail_closed(self):
        self.cloud.ready = False
        with self.assertRaises(ValueError):
            self.prepare("application")
        self.assertFalse((self.root / "packet/packet.json").exists())
        self.cloud.ready = True
        self.cloud.checksum_ok = False
        with (
            patch.object(packet, "require_source"),
            patch.object(prepare, "runtime_package", side_effect=runtime_fixture),
        ):
            with self.assertRaises(ValueError):
                packet.prepare(
                    self.root / "second",
                    REVISION,
                    config(),
                    "application",
                    self.cloud.client,
                    self.report,
                )
        self.assertFalse((self.root / "second/packet.json").exists())

    def test_changed_base_fails_preparation(self):
        def changed(directory, config, runtime):
            out = application_fixture(directory, config, runtime)
            path = out / "amb-sandbox.template.json"
            value = json.loads(path.read_text())
            value["Description"] = "unapproved base change"
            path.write_text(json.dumps(value))
            return out

        with (
            patch.object(packet, "require_source"),
            patch.object(prepare, "runtime_package", side_effect=runtime_fixture),
            patch.object(prepare, "build_application", side_effect=changed),
            patch.object(prepare, "verify_runtime_template"),
        ):
            with self.assertRaises(ValueError):
                packet.prepare(
                    self.root / "packet",
                    REVISION,
                    config(),
                    "application",
                    self.cloud.client,
                    self.report,
                )
        self.assertFalse((self.root / "packet/packet.json").exists())

    def test_wrong_live_runtime_arn_cannot_be_supplied_as_config(self):
        self.cloud.outputs[packet.RUNTIME_STACK]["AgentRuntimeArn"] = RUNTIME.replace(
            "abcdefghij", "0123456789"
        )
        with self.assertRaises(ValueError):
            self.prepare("application")

    def test_prepare_requires_clean_exact_git_source(self):
        repo = self.root / "git"
        repo.mkdir()
        for args in (
            ["init", "-q"],
            ["config", "user.email", "test@example.invalid"],
            ["config", "user.name", "Test"],
        ):
            subprocess.run(["git", *args], cwd=repo, check=True)
        (repo / "source.txt").write_text("source")
        subprocess.run(["git", "add", "."], cwd=repo, check=True)
        subprocess.run(["git", "commit", "-qm", "fixture"], cwd=repo, check=True)
        revision = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=repo, text=True
        ).strip()
        with patch.object(packet, "ROOT", repo):
            packet.require_source(revision)
            with self.assertRaises(ValueError):
                packet.require_source(REVISION)
            (repo / "source.txt").write_text("dirty")
            with self.assertRaises(ValueError):
                packet.require_source(revision)


if __name__ == "__main__":
    unittest.main()
