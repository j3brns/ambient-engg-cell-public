"""Routine release paths cannot rewrite administrator-owned ceilings."""

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from scripts import release_authorization as auth
from scripts import release_cloud as cloud
from scripts import release_live as live
from scripts import release_settings


class CeilingTests(unittest.TestCase):
    def test_admin_stack_targets_are_rejected_before_create(self):
        for name in ("CDKToolkit", "ambient-release-commissioning"):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "administrator"):
                cloud.validate_template_scope(name, {"Resources": {}}, None)

    def test_runtime_template_contains_no_iam(self):
        runtime = {"Resources": {"Runtime": {"Type": "AWS::BedrockAgentCore::Runtime"}}}
        cloud.validate_template_scope("ambient-agent-runtime", runtime, None)
        for kind in ("AWS::IAM::Role", "AWS::IAM::ManagedPolicy", "AWS::IAM::ServiceLinkedRole"):
            bad = copy.deepcopy(runtime)
            bad["Resources"]["Ceiling"] = {"Type": kind}
            with self.assertRaisesRegex(ValueError, "only its reviewed runtime"):
                cloud.validate_template_scope("ambient-agent-runtime", bad, None)

    def test_boundary_delta_is_never_adopted_as_approved(self):
        old = {
            "Resources": {
                "Ceiling": {
                    "Type": "AWS::IAM::ManagedPolicy",
                    "Properties": {"PolicyDocument": {"Statement": []}},
                }
            }
        }
        new = copy.deepcopy(old)
        new["Resources"]["Ceiling"]["Properties"]["PolicyDocument"] = {
            "Statement": [{"Effect": "Allow", "Action": "*", "Resource": "*"}]
        }
        with self.assertRaisesRegex(ValueError, "permission ceilings"):
            auth.apply_authorization_delta({}, old, new, [])

    def test_boundary_difference_stops_plan_before_publication(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            old = {"Resources": {"Ceiling": {"Properties": {"PolicyDocument": "old"}}}}
            (directory / "old.json").write_text(json.dumps(old))
            (directory / "desired.json").write_text(json.dumps({"Resources": {}}))
            packet = {
                "schema": 3,
                "authority": release_settings.authority_binding(),
                "stage": "application",
                "templates": {"CDKToolkit": "desired.json"},
                "snapshots": {"CDKToolkit": {"template": "old.json", "stack_id": "toolkit"}},
            }
            clients = Mock()
            with (
                patch.object(release_settings, "check_admin_snapshot", create=True),
                patch.object(cloud.cf, "snapshot_matches"),
                patch.object(cloud.release_assets, "prepare") as publish,
                patch.object(cloud, "create_change") as create,
            ):
                with self.assertRaisesRegex(ValueError, "External administrator"):
                    cloud.plan(directory, packet, clients, Mock())
            publish.assert_not_called()
            create.assert_not_called()

    def test_missing_admin_snapshot_and_admin_targets_rejected(self):
        with self.assertRaisesRegex(ValueError, "snapshot required"):
            live.routine_entries({"snapshots": {}}, {"change_sets": []})
        packet = {"snapshots": {"ambient-release-commissioning": {}}}
        with self.assertRaisesRegex(ValueError, "administrator stack"):
            live.routine_entries(packet, {"change_sets": [{"stack_name": "CDKToolkit"}]})

    def test_only_caller_inline_policy_can_change(self):
        old = {
            "Resources": {
                "Role": {
                    "Type": "AWS::IAM::Role",
                    "Properties": {"PermissionsBoundary": "frozen", "Policies": []},
                }
            }
        }
        packet = {
            "runtime": {"callers": {"chat": "arn:aws:iam::123:role/caller"}},
            "snapshots": {
                "amb-sandbox-MultiAgent": {
                    "resources": [{"logical_id": "Role", "physical_id": "caller"}]
                }
            },
        }
        new = copy.deepcopy(old)
        new["Resources"]["Role"]["Properties"]["Policies"] = [
            {"PolicyName": "Call", "PolicyDocument": {"Statement": []}}
        ]
        live.validate_application_iam(old, new, packet)
        new["Resources"]["Role"]["Properties"]["PermissionsBoundary"] = "wider"
        with self.assertRaisesRegex(ValueError, "identity or ceiling"):
            live.validate_application_iam(old, new, packet)
        new = copy.deepcopy(old)
        new["Resources"]["Role"]["Properties"]["Policies"] = [{"PolicyName": "New"}]
        packet["runtime"]["callers"] = {}
        with self.assertRaisesRegex(ValueError, "identity or ceiling"):
            live.validate_application_iam(old, new, packet)

    def test_slr_single_statement_document_is_normalized(self):
        statement = {
            "Effect": "Allow",
            "Action": ["bedrock-agentcore:CreateWorkloadIdentity"],
            "Resource": "*",
        }
        source = {"Version": "2012-10-17", "Statement": statement}
        self.assertEqual(auth.document(source)["Statement"], [statement])
        self.assertIs(source["Statement"], statement)
        with self.assertRaisesRegex(ValueError, "Malformed"):
            auth.document({"Statement": "invalid"})

    def test_service_linked_role_and_attached_default_document_are_captured(self):
        iam = Mock()
        account = "619827396949"
        name = "AWSServiceRoleForBedrockAgentCoreRuntimeIdentity"
        path = "/aws-service-role/runtime-identity.bedrock-agentcore.amazonaws.com/"
        arn = f"arn:aws:iam::{account}:role{path}{name}"
        policy = "arn:aws:iam::aws:policy/aws-service-role/BedrockAgentCoreRuntimeIdentityServiceRolePolicy"
        trust = {
            "Statement": {
                "Effect": "Allow",
                "Principal": {"Service": "runtime-identity.bedrock-agentcore.amazonaws.com"},
                "Action": "sts:AssumeRole",
            }
        }
        iam.get_role.return_value = {
            "Role": {
                "Arn": arn,
                "RoleId": "AROASLR123",
                "Path": path,
                "AssumeRolePolicyDocument": trust,
            }
        }
        iam.list_attached_role_policies.return_value = {"AttachedPolicies": [{"PolicyArn": policy}]}
        iam.list_role_policies.return_value = {"PolicyNames": []}
        iam.get_policy.return_value = {"Policy": {"DefaultVersionId": "v1"}}
        iam.get_policy_version.return_value = {
            "PolicyVersion": {
                "Document": {
                    "Statement": {
                        "Effect": "Allow",
                        "Action": "bedrock-agentcore:CreateWorkloadIdentity",
                        "Resource": "*",
                    }
                }
            }
        }
        result = auth.capture_authorization(
            lambda _: iam, [{"type": "AWS::IAM::ServiceLinkedRole", "physical_id": name}], account
        )
        self.assertEqual(result["roles"][arn]["attached"], [policy])
        self.assertIsInstance(result["roles"][arn]["trust"]["Statement"], list)
        self.assertIsInstance(result["policies"][policy]["document"]["Statement"], list)

    def test_executor_source_ceiling_checked_before_live_or_mutation(self):
        from infrastructure import release_permissions

        account = "619827396949"
        role_arn = f"arn:aws:iam::{account}:role/cdk-hnb659fds-cfn-exec-role-{account}-us-east-1"
        documents = {
            f"arn:aws:iam::{account}:policy/execution-{i}": {
                "Statement": [{"Effect": "Deny", "Action": "iam:*", "Resource": "*"}]
            }
            for i in range(3)
        }
        saved = {
            "roles": {
                role_arn: {
                    "boundary": None,
                    "inline": {},
                    "attached": list(documents),
                    "trust": {
                        "Version": "2012-10-17",
                        "Statement": [
                            {
                                "Effect": "Allow",
                                "Action": "sts:AssumeRole",
                                "Principal": {"Service": "cloudformation.amazonaws.com"},
                            }
                        ],
                    },
                }
            },
            "policies": {arn: {"version": "v1", "document": doc} for arn, doc in documents.items()},
        }
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            path = directory / "authorization.json"
            packet = {
                "account": account,
                "region": "us-east-1",
                "config": {
                    "execution_role_arn": role_arn,
                    "application_boundary_arn": f"arn:aws:iam::{account}:policy/ambient-sandbox-application-boundary",
                },
                "snapshots": {"CDKToolkit": {"authorization": "authorization.json"}},
            }
            with patch.object(
                release_permissions,
                "executor_policy_documents",
                return_value=documents,
                create=True,
            ):
                path.write_text(json.dumps(saved))
                live.verify_executor_snapshot(directory, packet)
                bad = copy.deepcopy(saved)
                bad["policies"][next(iter(documents))]["document"] = {
                    "Statement": [{"Effect": "Allow", "Action": "iam:*", "Resource": "*"}]
                }
                path.write_text(json.dumps(bad))
                with self.assertRaisesRegex(ValueError, "ceilings differ"):
                    live.verify_executor_snapshot(directory, packet)
                for field, value in (
                    ("inline", {"Extra": {}}),
                    ("boundary", "unexpected"),
                    ("attached", []),
                    ("trust", {"Statement": [{"Principal": {"AWS": "*"}}]}),
                ):
                    bad = copy.deepcopy(saved)
                    bad["roles"][role_arn][field] = value
                    path.write_text(json.dumps(bad))
                    with self.assertRaisesRegex(ValueError, "authority differs"):
                        live.verify_executor_snapshot(directory, packet)
