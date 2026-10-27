"""Offline review outputs cannot silently become administrator bootstrap defaults."""

import json
import re
import zipfile

import pytest

from infrastructure.bootstrap_policies import role_path
from infrastructure.bootstrap_review import (
    custom_template,
    packet,
    requirements,
    schema_inventory,
    validation_script,
    write_packet,
)

ACCOUNT = "111111111111"
CALLER = f"arn:aws:iam::{ACCOUNT}:role/deploy-fixture"
BOUNDARY = f"arn:aws:iam::{ACCOUNT}:policy/rehearsal-boundary"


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
    return {
        "Resources": resources,
        "Parameters": {"CloudFormationExecutionPolicies": {}, "FileAssetsBucketKmsKeyId": {}},
    }


def test_admin_fallback_and_deploy_teardown_authority_removed():
    original = standard()
    result = custom_template(original, ACCOUNT, [CALLER], BOUNDARY)
    assert "AdministratorAccess" not in json.dumps(result)
    assert result["Resources"]["SandboxApplicationBoundary"]["Properties"]["PolicyDocument"]
    attached = result["Resources"]["CloudFormationExecutionRole"]["Properties"]["ManagedPolicyArns"]
    assert attached and all(item["Ref"].startswith("SandboxExecutionPolicy") for item in attached)
    assert result["Parameters"]["FileAssetsBucketKmsKeyId"]["Default"] == "AWS_MANAGED_KEY"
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
    result = custom_template(standard(), ACCOUNT, [CALLER], BOUNDARY)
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
        custom_template(standard(), ACCOUNT, [caller], BOUNDARY)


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
                        "Role": {
                            "Type": "AWS::IAM::Role",
                            "Properties": {
                                "PermissionsBoundary": BOUNDARY,
                                "Path": role_path(BOUNDARY),
                            },
                        },
                    }
                }
            )
        )
    (tmp_path / "manifest.json").write_text(json.dumps({"artifacts": artifacts}))
    result = requirements(
        tmp_path,
        {"AWS::S3::Bucket": {"handlers": {"create": {"permissions": ["s3:CreateBucket"]}}}},
        ACCOUNT,
        BOUNDARY,
    )
    assert result["resource_types"]["AWS::S3::Bucket"]["handler_actions"] == ["s3:CreateBucket"]
    assert result["resource_types"]["Custom::Example"]["schema_actions_missing"]
    with pytest.raises(ValueError):
        requirements(tmp_path, {}, "222222222222", BOUNDARY)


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
        packet(tmp_path, path, tmp_path / "missing.zip", ACCOUNT, [CALLER], BOUNDARY)


def test_validation_script_has_only_read_operations():
    script = validation_script(ACCOUNT, "/ambient-sandbox/test/")
    assert "aws iam list-roles" in script
    assert "aws accessanalyzer validate-policy" in script
    assert "aws cloudformation validate-template" in script
    calls = set(re.findall(r"& aws ([a-z-]+) ([a-z-]+)", script))
    assert calls == {
        ("sts", "get-caller-identity"),
        ("iam", "list-roles"),
        ("accessanalyzer", "validate-policy"),
        ("cloudformation", "validate-template"),
    }
    assert "approved = $false" in script


def test_packet_exports_exact_embedded_policies_and_hashes(tmp_path):
    template = custom_template(standard(), ACCOUNT, [CALLER], BOUNDARY)
    result = {"template": template, "review": {"application_role_path": "/ambient-sandbox/test/"}}
    write_packet(result, tmp_path, ACCOUNT)
    for name, expected in result["review"]["validation_files"].items():
        import hashlib

        assert hashlib.sha256((tmp_path / name).read_bytes()).hexdigest() == expected
    boundary = json.loads((tmp_path / "application-boundary.json").read_text())
    assert (
        boundary
        == template["Resources"]["SandboxApplicationBoundary"]["Properties"]["PolicyDocument"]
    )


def test_packet_refuses_stale_or_user_populated_output(tmp_path):
    marker = tmp_path / "keep.txt"
    marker.write_text("preserve")
    with pytest.raises(ValueError, match="fresh"):
        write_packet({}, tmp_path, ACCOUNT)
    assert marker.read_text() == "preserve"


def test_packet_retains_all_exact_source_inputs(tmp_path):
    import hashlib

    inputs = {}
    review = {"application_role_path": "/ambient-sandbox/test/"}
    for name, key in {
        "standard.yml": "standard_sha256",
        "schemas.zip": "schema_archive_sha256",
        "assembly-review.json": "assembly_review_sha256",
    }.items():
        path = tmp_path / name
        path.write_text(name)
        inputs[name] = path
        review[key] = hashlib.sha256(path.read_bytes()).hexdigest()
    result = {
        "template": custom_template(standard(), ACCOUNT, [CALLER], BOUNDARY),
        "review": review,
        "inputs": inputs,
    }
    output = tmp_path / "packet"
    write_packet(result, output, ACCOUNT)
    for name, source in inputs.items():
        assert (output / "inputs" / name).read_bytes() == source.read_bytes()
        assert f"inputs/{name}" in review["validation_files"]


def test_operational_review_changes_only_the_application_boundary():
    prefix = f"arn:aws:iam::{ACCOUNT}:role{role_path(BOUNDARY)}amb-sandbox-MultiAgent-ambsandbox"
    callers = {
        "chat_execution": prefix + "ChatExecutionRole3-abcdefghijkl",
        "job_execution": prefix + "TaskExecutionRoleF-abcdefghijkl",
    }
    runtime = f"arn:aws:bedrock-agentcore:us-east-1:{ACCOUNT}:runtime/ambient_hello-abcdefghij"
    baseline = custom_template(standard(), ACCOUNT, [CALLER], BOUNDARY)
    updated = custom_template(standard(), ACCOUNT, [CALLER], BOUNDARY, runtime, callers)
    old_boundary = baseline["Resources"].pop("SandboxApplicationBoundary")
    new_boundary = updated["Resources"].pop("SandboxApplicationBoundary")
    assert updated == baseline
    old_boundary["Properties"].pop("PolicyDocument")
    document = new_boundary["Properties"].pop("PolicyDocument")
    assert new_boundary == old_boundary
    grant = next(s for s in document["Statement"] if s["Sid"] == "SelectedAgentRuntimeInvocation")
    assert grant["Action"] == ["bedrock-agentcore:InvokeAgentRuntime"]
    assert grant["Condition"] == {"ArnEquals": {"aws:PrincipalArn": list(callers.values())}}
    with pytest.raises(ValueError):
        custom_template(standard(), ACCOUNT, [CALLER], BOUNDARY, runtime, None)
