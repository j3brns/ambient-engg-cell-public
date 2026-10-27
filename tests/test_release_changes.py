"""Offline approval-binding and recovery contracts for release change sets."""

import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from scripts import release_changes as changes


class FakeCloudFormation:
    def __init__(self):
        self.previous = {
            "Resources": {
                "SandboxApplicationBoundary": {
                    "Type": "AWS::IAM::ManagedPolicy",
                    "Properties": {"PolicyDocument": {"Version": "old"}},
                }
            }
        }
        self.desired = copy.deepcopy(self.previous)
        self.desired["Resources"]["SandboxApplicationBoundary"]["Properties"]["PolicyDocument"] = {
            "Version": "reviewed"
        }
        self.entry = {
            "stack_id": "arn:aws:cloudformation:us-east-1:619827396949:stack/CDKToolkit/owned",
            "stack_name": "CDKToolkit",
            "change_set_id": "reviewed-id",
            "change_set_name": "reviewed-name",
            "role_arn": None,
            "capabilities": ["CAPABILITY_NAMED_IAM"],
            "parameters": [{"ParameterKey": "Qualifier", "ParameterValue": "sandbox"}],
        }
        self.change = {
            "Type": "Resource",
            "ResourceChange": {
                "LogicalResourceId": "SandboxApplicationBoundary",
                "Action": "Modify",
                "ResourceType": "AWS::IAM::ManagedPolicy",
                "Replacement": "False",
                "Scope": ["Properties"],
                "Details": [
                    {
                        "Target": {
                            "Attribute": "Properties",
                            "Name": "PolicyDocument",
                            "RequiresRecreation": "Never",
                        },
                        "Evaluation": "Static",
                        "ChangeSource": "DirectModification",
                    }
                ],
            },
        }
        self.page = {
            "StackId": self.entry["stack_id"],
            "StackName": "CDKToolkit",
            "ChangeSetId": "reviewed-id",
            "ChangeSetName": "reviewed-name",
            "Status": "CREATE_COMPLETE",
            "ExecutionStatus": "AVAILABLE",
            "Capabilities": ["CAPABILITY_NAMED_IAM"],
            "Parameters": copy.deepcopy(self.entry["parameters"]),
            "Changes": [self.change],
        }
        self.current = {"StackId": self.entry["stack_id"], "StackStatus": "UPDATE_COMPLETE"}
        self.second = None
        self.calls = []
        self.actual_template = self.desired

    def describe_change_set(self, **kwargs):
        self.calls.append(kwargs)
        return copy.deepcopy(self.second if kwargs.get("NextToken") else self.page)

    def describe_stacks(self, **_kwargs):
        return {"Stacks": [copy.deepcopy(self.current)]}

    def get_template(self, **_kwargs):
        return {"TemplateBody": copy.deepcopy(self.actual_template)}

    def inspect(self):
        return changes.inspect_change(self, self.entry, self.desired, self.previous)


class ReleaseFilesTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def test_relative_file_stays_in_release_directory(self):
        self.assertEqual(
            changes.safe_file(self.root, "inputs/template.json"), self.root / "inputs/template.json"
        )

    def test_escaping_and_absolute_paths_are_rejected(self):
        for name in ("", "../outside", "inputs/../../outside", "/tmp/outside"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                changes.safe_file(self.root, name)

    def test_symlink_file_and_ancestor_are_rejected(self):
        (self.root / "target").mkdir()
        (self.root / "linked").symlink_to(self.root / "target", target_is_directory=True)
        (self.root / "file").symlink_to(self.root / "missing")
        for name in ("linked/child.json", "file"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                changes.safe_file(self.root, name)

    def test_plan_inventory_binds_bytes_and_each_template(self):
        raw = b'{"Resources":{}}'
        (self.root / "template.json").write_bytes(raw)
        sha = hashlib.sha256(raw).hexdigest()
        plan = {
            "files": {"template.json": sha},
            "change_sets": [{"template": "template.json", "template_sha256": sha}],
        }
        changes.verify_plan_files(self.root, plan)
        plan["change_sets"][0]["template_sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            changes.verify_plan_files(self.root, plan)
        plan["change_sets"][0]["template_sha256"] = sha
        (self.root / "template.json").write_bytes(raw + b"\n")
        with self.assertRaises(ValueError):
            changes.verify_plan_files(self.root, plan)

    def test_journal_retains_intent_before_effect_and_merges_receipt(self):
        journal = changes.Journal(self.root, "approved-packet")
        journal.record("execute", request_token="stable-token", state="intent")
        recovered = changes.Journal(self.root, "approved-packet")
        self.assertEqual(
            recovered.entry("execute"), {"request_token": "stable-token", "state": "intent"}
        )
        recovered.record("execute", state="accepted")
        self.assertEqual(
            changes.Journal(self.root, "approved-packet").entry("execute"),
            {"request_token": "stable-token", "state": "accepted"},
        )
        self.assertFalse((self.root / "transaction.tmp").exists())

    def test_journal_rejects_other_packet_or_invalid_operations(self):
        changes.Journal(self.root, "first").record("upload", state="intent")
        with self.assertRaises(ValueError):
            changes.Journal(self.root, "second")
        (self.root / "transaction.json").write_text(
            json.dumps({"packet_sha256": "first", "operations": []})
        )
        with self.assertRaises(ValueError):
            changes.Journal(self.root, "first")


class PaginationTests(unittest.TestCase):
    def test_all_pages_are_read_with_original_arguments(self):
        client = Mock()
        client.describe_stack_events.side_effect = [
            {"StackEvents": [], "NextToken": "second"},
            {"StackEvents": [{"ClientRequestToken": "approved"}]},
        ]
        self.assertTrue(changes.execution_seen(client, "owned-stack", "approved"))
        self.assertEqual(
            client.describe_stack_events.call_args.kwargs,
            {"StackName": "owned-stack", "NextToken": "second"},
        )

    def test_repeating_pagination_token_fails_closed(self):
        client = Mock()
        client.describe_stack_events.return_value = {"StackEvents": [], "NextToken": "same"}
        with self.assertRaisesRegex(ValueError, "pagination"):
            changes.execution_seen(client, "owned-stack", "approved")
        self.assertEqual(client.describe_stack_events.call_count, 2)

    def test_page_identity_drift_is_rejected(self):
        client = FakeCloudFormation()
        client.page["NextToken"] = "second"
        client.second = copy.deepcopy(client.page)
        client.second.pop("NextToken")
        client.second["ChangeSetId"] = "unreviewed"
        with self.assertRaises(ValueError):
            client.inspect()

    def test_bad_resource_on_later_page_is_not_ignored(self):
        client = FakeCloudFormation()
        client.page["NextToken"] = "second"
        client.second = copy.deepcopy(client.page)
        client.second.pop("NextToken")
        client.second["Changes"][0]["ResourceChange"]["LogicalResourceId"] = "UnapprovedBucket"
        with self.assertRaises(ValueError):
            client.inspect()
        self.assertEqual(len(client.calls), 2)


class ChangeReviewTests(unittest.TestCase):
    def test_reviewed_boundary_only_modification_is_accepted(self):
        client = FakeCloudFormation()
        result = client.inspect()
        self.assertEqual(result["execution_status"], "AVAILABLE")
        self.assertEqual(
            result["changes"][0]["ResourceChange"]["LogicalResourceId"],
            "SandboxApplicationBoundary",
        )
        client.entry["changes"] = result["changes"]
        self.assertEqual(client.inspect(), result)

    def test_identity_status_and_capability_drift_are_rejected(self):
        for field, value in (
            ("StackId", "another-stack"),
            ("StackName", "another-name"),
            ("ChangeSetId", "another-change"),
            ("ChangeSetName", "another-name"),
            ("Status", "FAILED"),
            ("Capabilities", ["CAPABILITY_AUTO_EXPAND"]),
        ):
            client = FakeCloudFormation()
            client.page[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                client.inspect()

    def test_live_role_or_stack_replacement_is_rejected(self):
        for field, value in (
            ("RoleARN", "arn:aws:iam::619827396949:role/other"),
            ("StackId", "another-stack"),
        ):
            client = FakeCloudFormation()
            client.current[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                client.inspect()

    def test_full_template_is_compared_including_nonresource_fields(self):
        client = FakeCloudFormation()
        client.actual_template = copy.deepcopy(client.desired)
        client.actual_template["Outputs"] = {"Unexpected": {"Value": "changed"}}
        with self.assertRaises(ValueError):
            client.inspect()

    def test_parameters_include_resolved_ssm_values_and_reject_duplicates(self):
        values = [{"ParameterKey": "Version", "ParameterValue": "/version", "ResolvedValue": "1"}]
        self.assertEqual(
            changes.parameters(values),
            {"Version": {"ParameterValue": "/version", "ResolvedValue": "1"}},
        )
        with self.assertRaises(ValueError):
            changes.parameters(values + values)
        client = FakeCloudFormation()
        client.entry["parameters"] = values
        client.page["Parameters"] = copy.deepcopy(values)
        client.page["Parameters"][0]["ResolvedValue"] = "2"
        with self.assertRaises(ValueError):
            client.inspect()

    def test_updates_reject_add_remove_and_replacement(self):
        for field, value in (
            ("Action", "Add"),
            ("Action", "Remove"),
            ("Replacement", "True"),
            ("Replacement", "Conditional"),
        ):
            client = FakeCloudFormation()
            client.change["ResourceChange"][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                client.inspect()

    def test_property_recreation_is_rejected(self):
        for value in ("Always", "Conditionally"):
            client = FakeCloudFormation()
            client.change["ResourceChange"]["Details"][0]["Target"]["RequiresRecreation"] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                client.inspect()

    def test_toolkit_cannot_modify_another_resource_even_if_template_matches(self):
        client = FakeCloudFormation()
        for document in (client.desired, client.previous):
            document["Resources"]["OtherPolicy"] = document["Resources"].pop(
                "SandboxApplicationBoundary"
            )
        client.change["ResourceChange"]["LogicalResourceId"] = "OtherPolicy"
        with self.assertRaises(ValueError):
            client.inspect()

    def test_toolkit_cannot_modify_policy_name_or_resource_attributes(self):
        for mode in ("name", "scope"):
            client = FakeCloudFormation()
            resource = client.change["ResourceChange"]
            if mode == "name":
                resource["Details"][0]["Target"]["Name"] = "ManagedPolicyName"
            else:
                resource["Scope"] = ["Properties", "DeletionPolicy"]
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                client.inspect()

    def test_approved_change_details_cannot_drift(self):
        client = FakeCloudFormation()
        client.entry["changes"] = client.inspect()["changes"]
        client.change["ResourceChange"]["Details"][0]["Evaluation"] = "Dynamic"
        with self.assertRaises(ValueError):
            client.inspect()

    def test_raw_provider_property_context_is_not_retained(self):
        client = FakeCloudFormation()
        resource = client.change["ResourceChange"]
        resource["BeforeContext"] = "PRIVATE-PROVIDER-PAYLOAD"
        resource["Details"][0]["Target"]["BeforeValue"] = "PRIVATE-PROVIDER-PAYLOAD"
        self.assertNotIn("PRIVATE-PROVIDER-PAYLOAD", json.dumps(client.inspect()))

    def test_runtime_creation_accepts_additions_but_rejects_modifications(self):
        client = FakeCloudFormation()
        client.entry["stack_name"] = client.page["StackName"] = "ambient-agent-runtime"
        client.previous = None
        client.change["ResourceChange"]["Action"] = "Add"
        client.inspect()
        client.change["ResourceChange"]["Action"] = "Modify"
        with self.assertRaises(ValueError):
            client.inspect()


if __name__ == "__main__":
    unittest.main()
