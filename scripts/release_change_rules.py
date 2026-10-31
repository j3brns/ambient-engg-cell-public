"""Narrow CloudFormation replacement rules for reviewed application releases."""

from scripts import release_changes as cf


def application_conditional_replacement(
    change: dict, resources: dict, previous: dict, changed: set[str]
) -> bool:
    """Allow only function-dependent permissions and the stable frontend deployment."""
    logical = change["LogicalResourceId"]
    resource, old = resources[logical], previous[logical]
    details = change.get("Details", [])

    def caused_by_changed(*types):
        return all(
            detail.get("Evaluation") == "Dynamic"
            and isinstance(detail.get("CausingEntity"), str)
            and detail["CausingEntity"].rsplit(".", 1)[0] in changed
            and resources[detail["CausingEntity"].rsplit(".", 1)[0]]["Type"] in types
            for detail in details
        )

    if resource["Type"] == "AWS::Lambda::Permission":
        return (
            bool(details)
            and caused_by_changed("AWS::Lambda::Function", "AWS::Events::Rule")
            and all(
                detail.get("Target", {}).get("Name") in {"FunctionName", "SourceArn"}
                and detail.get("Target", {}).get("RequiresRecreation") == "Always"
                for detail in details
            )
        )
    if resource["Type"] == "AWS::ApiGateway::Method":
        return (
            bool(details)
            and caused_by_changed("AWS::Lambda::Function")
            and all(
                detail.get("Target", {}).get("Name") == "Integration"
                and detail.get("Target", {}).get("RequiresRecreation") == "Never"
                for detail in details
            )
        )
    if resource["Type"] == "AWS::IAM::Policy":
        return (
            bool(details)
            and caused_by_changed("AWS::Lambda::Function")
            and all(
                detail.get("Target", {}).get("Name") == "PolicyDocument"
                and detail.get("Target", {}).get("RequiresRecreation") == "Never"
                for detail in details
            )
        )
    if resource["Type"] == "Custom::CDKBucketDeployment":
        return (
            {
                key: value
                for key, value in resource["Properties"].items()
                if key != "SourceObjectKeys"
            }
            == {key: value for key, value in old["Properties"].items() if key != "SourceObjectKeys"}
            and resource["Properties"].get("SourceObjectKeys")
            != old["Properties"].get("SourceObjectKeys")
            and len(details) == 1
            and details[0].get("Target", {}).get("Name") == "SourceObjectKeys"
            and details[0].get("Target", {}).get("RequiresRecreation") == "Conditionally"
        )
    return False


def inspect_release_change(cfn, entry: dict, desired: dict, previous: dict | None) -> dict:
    allow = (
        application_conditional_replacement
        if entry["stack_name"] == "amb-sandbox-MultiAgent"
        else None
    )
    return cf.inspect_change(cfn, entry, desired, previous, allow)
