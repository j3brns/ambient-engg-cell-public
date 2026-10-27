"""Read back administrator-owned toolkit authorization without provisioning effects."""

from scripts import release_changes as cf


def verify_toolkit_authorization(directory, review, desired, clients, completed: bool) -> None:
    from scripts.release_authorization import (
        capture_authorization,
        compare_authorization,
        validate_authorization,
    )
    from scripts.release_live import physical_resources

    snapshot = _load(directory, "inputs/toolkit-snapshot.json")
    expected = _load(directory, "inputs/toolkit-authorization.json")
    identity = _load(directory, "inputs/release-identity.json")
    validate_authorization(expected, review["account"])
    resources = physical_resources(clients("cloudformation"), review["stack_id"])
    if sorted(resources, key=lambda value: value["logical_id"]) != sorted(
        snapshot["resources"], key=lambda value: value["logical_id"]
    ):
        raise ValueError("Toolkit physical resource identities changed")
    if completed:
        boundary = identity["application_boundary_arn"]
        if boundary not in expected["policies"]:
            raise ValueError("Toolkit boundary is absent from the approved snapshot")
        expected["policies"][boundary] = {
            "version": None,
            "document": desired["Resources"]["SandboxApplicationBoundary"]["Properties"][
                "PolicyDocument"
            ],
        }
    actual = capture_authorization(clients, resources, review["account"])
    compare_authorization(actual, expected)


def _load(directory, relative):
    import json

    return json.loads(cf.safe_file(directory, relative).read_text())
