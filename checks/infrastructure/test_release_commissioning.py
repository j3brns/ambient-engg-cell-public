"""Administrator owns five ceilings, five roles and the retained service role."""

import json

from infrastructure.release_commissioning import runtime_config, synthesize
from infrastructure.runtime_access import runtime_ceiling, runtime_trust
from tests.test_release_commissioning import settings


def test_commissioning_has_only_bounded_roles_and_matching_boundaries(tmp_path):
    template = synthesize(settings(), tmp_path / "assembly")
    resources = template["Resources"]
    roles = [r["Properties"] for r in resources.values() if r["Type"] == "AWS::IAM::Role"]
    policies = {
        k: r["Properties"]["PolicyDocument"]
        for k, r in resources.items()
        if r["Type"] == "AWS::IAM::ManagedPolicy"
    }
    assert len(roles) == len(policies) == 5
    assert len(resources) == 11
    assert len(json.dumps(template, separators=(",", ":")).encode()) <= 51200
    for role in roles:
        assert "Policies" not in role
        assert role["ManagedPolicyArns"] == [role["PermissionsBoundary"]]
        assert role["PermissionsBoundary"]["Ref"] in policies
        if role["Path"] == "/ambient-release/":
            assert role["MaxSessionDuration"] == 3600
            assert role["AssumeRolePolicyDocument"]["Statement"][0]["Principal"] == {
                "AWS": settings()["source_role_arn"]
            }
            assert role["AssumeRolePolicyDocument"]["Statement"][0]["Action"] == "sts:AssumeRole"
    for key in ("RuntimeRole", "RuntimeBoundary", "RuntimeIdentityServiceRole"):
        assert resources[key]["DeletionPolicy"] == "Retain"
        assert resources[key]["UpdateReplacePolicy"] == "Retain"
    assert resources["RuntimeIdentityServiceRole"]["Properties"] == {
        "AWSServiceName": "runtime-identity.bedrock-agentcore.amazonaws.com"
    }
    expected = runtime_ceiling(runtime_config(settings()))
    actual = policies["RuntimeBoundary"]
    for document in (expected, actual):
        for statement in document["Statement"]:
            for key in ("Action", "Resource"):
                if isinstance(statement[key], str):
                    statement[key] = [statement[key]]
    assert actual == expected
    role = resources["RuntimeRole"]["Properties"]
    assert role["Path"] == "/ambient-agent-runtime/"
    assert role["AssumeRolePolicyDocument"] == runtime_trust(runtime_config(settings()))
