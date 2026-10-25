"""Offline review outputs cannot silently become administrator bootstrap defaults."""

import json
import zipfile

import pytest

from infrastructure.bootstrap_review import custom_template, packet, requirements, schema_inventory

ACCOUNT = "111111111111"
CALLER = f"arn:aws:iam::{ACCOUNT}:role/deploy-fixture"


def standard():
    names = [
        "CloudFormationExecutionRole",
        "DeploymentActionRole",
        "FilePublishingRole",
        "LookupRole",
        "ImagePublishingRole",
    ]
    resources = {name: {"Properties": {}} for name in names}
    deployment = resources["DeploymentActionRole"]["Properties"]
    deployment["Policies"] = [
        {
            "PolicyDocument": {
                "Statement": [
                    {
                        "Sid": "DeployPermissions",
                        "Action": ["cloudformation:CreateChangeSet"],
                        "Resource": "*",
                        "Effect": "Allow",
                    },
                    {
                        "Sid": "CliPermissions",
                        "Action": ["cloudformation:DeleteStack"],
                        "Resource": "*",
                        "Effect": "Allow",
                    },
                    {
                        "Sid": "PipelineCrossAccountArtifactsBucket",
                        "Action": ["s3:*"],
                        "Resource": "*",
                        "Effect": "Allow",
                    },
                ]
            }
        }
    ]
    return {"Resources": resources, "Parameters": {"CloudFormationExecutionPolicies": {}}}


def test_admin_fallback_and_deploy_teardown_authority_removed():
    original = standard()
    result = custom_template(original, ACCOUNT, [CALLER])
    assert "AdministratorAccess" not in json.dumps(result)
    assert "Default" not in result["Parameters"]["SandboxExecutionPolicyArn"]
    props = result["Resources"]["DeploymentActionRole"]["Properties"]
    assert props["ManagedPolicyArns"] == []
    statements = props["Policies"][0]["PolicyDocument"]["Statement"]
    assert any(
        s["Effect"] == "Deny" and "cloudformation:DeleteStack" in s["Action"] for s in statements
    )
    assert not any(
        s["Effect"] == "Allow" and "cloudformation:DeleteStack" in s["Action"] for s in statements
    )
    assert "SandboxExecutionPolicyArn" not in json.dumps(original)


def test_exact_caller_trust_and_unused_roles_closed():
    result = custom_template(standard(), ACCOUNT, [CALLER])
    for name in ("DeploymentActionRole", "FilePublishingRole"):
        statement = result["Resources"][name]["Properties"]["AssumeRolePolicyDocument"][
            "Statement"
        ][0]
        assert statement["Principal"]["AWS"] == [CALLER]
    for name in ("LookupRole", "ImagePublishingRole"):
        statements = result["Resources"][name]["Properties"]["AssumeRolePolicyDocument"][
            "Statement"
        ]
        assert all(statement["Effect"] == "Deny" for statement in statements)


@pytest.mark.parametrize("caller", ["*", "arn:aws:iam::222222222222:role/other", ""])
def test_broad_or_cross_account_trust_rejected(caller):
    with pytest.raises(ValueError):
        custom_template(standard(), ACCOUNT, [caller])


def test_inventory_reports_custom_and_unknown_resources(tmp_path):
    artifacts = {}
    for name in ("amb-sandbox", "amb-sandbox-MultiAgent"):
        filename = name + ".template.json"
        artifacts[name] = {
            "type": "aws:cloudformation:stack",
            "environment": f"aws://{ACCOUNT}/us-east-1",
            "properties": {"templateFile": filename},
        }
        (tmp_path / filename).write_text(
            json.dumps(
                {
                    "Resources": {
                        "Known": {"Type": "AWS::S3::Bucket"},
                        "Custom": {"Type": "Custom::Example"},
                    }
                }
            )
        )
    (tmp_path / "manifest.json").write_text(json.dumps({"artifacts": artifacts}))
    result = requirements(
        tmp_path,
        {"AWS::S3::Bucket": {"handlers": {"create": {"permissions": ["s3:CreateBucket"]}}}},
        ACCOUNT,
    )
    assert result["resource_types"]["AWS::S3::Bucket"]["handler_actions"] == ["s3:CreateBucket"]
    assert result["resource_types"]["Custom::Example"]["schema_actions_missing"]
    with pytest.raises(ValueError):
        requirements(tmp_path, {}, "222222222222")


def test_duplicate_schema_archive_rejected(tmp_path):
    path = tmp_path / "schemas.zip"
    with zipfile.ZipFile(path, "w") as archive:
        for filename in ("a.json", "b.json"):
            archive.writestr(filename, json.dumps({"typeName": "AWS::S3::Bucket"}))
    with pytest.raises(ValueError):
        schema_inventory(path)


def test_unpinned_bootstrap_template_rejected_before_other_inputs(tmp_path):
    path = tmp_path / "standard.yml"
    path.write_text("Resources: {}")
    with pytest.raises(ValueError, match="pinned CLI"):
        packet(tmp_path, path, tmp_path / "missing.zip", ACCOUNT, [CALLER])
