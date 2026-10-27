"""Actual synthesis of eight isolated commissioning IAM resources."""

from infrastructure.release_commissioning import synthesize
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
    assert len(roles) == len(policies) == 4
    assert len(resources) == 8
    for role in roles:
        assert role["Path"] == "/ambient-release/"
        assert role["MaxSessionDuration"] == 3600
        assert role["Policies"][0]["PolicyDocument"] == policies[role["PermissionsBoundary"]["Ref"]]
        trust = role["AssumeRolePolicyDocument"]["Statement"]
        assert len(trust) == 1
        assert trust[0]["Action"] == "sts:AssumeRoleWithWebIdentity"
