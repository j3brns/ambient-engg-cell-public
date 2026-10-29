"""Offline commissioning permissions; review grants separately from source approval.

Runtime creation and Lambda mapping enumeration require wildcard resources.
Routine releases cannot change IAM policy, trust or boundary documents.
Human-administered ceilings and the retained CDK executor constrain delegation.
"""

import hashlib
import json
import re

from infrastructure.bootstrap_policies import build_policies, role_path

FIELDS = {
    "account",
    "region",
    "bucket",
    "application_boundary_arn",
    "runtime_name",
    "role_arns",
    "policy_arns",
    "scheduler_rule_arn",
    "queue_arn",
    "task_table_arn",
    "code_kms_key_arn",
}
AWS_POLICIES = {
    "arn:aws:iam::aws:policy/aws-service-role/BedrockAgentCoreRuntimeIdentityServiceRolePolicy",
    "arn:aws:iam::aws:policy/ReadOnlyAccess",
    "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole",
    "arn:aws:iam::aws:policy/service-role/AmazonAPIGatewayPushToCloudWatchLogs",
}


def grant(actions: str, resources, condition=None) -> dict:
    result = {"Effect": "Allow", "Action": actions.split(), "Resource": resources}
    if condition:
        result["Condition"] = condition
    return result


def identities(config: dict) -> dict:
    if not isinstance(config, dict) or set(config) != FIELDS:
        raise ValueError("Exact commissioning configuration required")
    c = dict(config)
    account = c["account"]
    if not isinstance(account, str) or not re.fullmatch(r"[0-9]{12}", account):
        raise ValueError("Exact AWS account required")
    if c["region"] != "us-east-1":
        raise ValueError("Only the reviewed region is supported")
    if c["bucket"] != f"cdk-hnb659fds-assets-{account}-us-east-1":
        raise ValueError("Expected the existing standard bootstrap bucket")
    if (
        c["application_boundary_arn"]
        != f"arn:aws:iam::{account}:policy/ambient-sandbox-application-boundary"
    ):
        raise ValueError("Expected the existing application boundary")
    if c["runtime_name"] != "ambient_cell_agent":
        raise ValueError("Expected the reviewed runtime name")
    base = f"arn:aws:iam::{account}:"
    name = c["runtime_name"]
    c["runtime_role"] = base + f"role/ambient-agent-runtime/{name}-execution"
    c["runtime_boundary"] = base + f"policy/ambient-agent-runtime/{name}-boundary"
    c["slr"] = (
        base
        + "role/aws-service-role/runtime-identity.bedrock-agentcore.amazonaws.com/AWSServiceRoleForBedrockAgentCoreRuntimeIdentity"
    )
    c["cdk_roles"] = [
        base + f"role/cdk-hnb659fds-{kind}-role-{account}-us-east-1"
        for kind in ("deploy", "file-publishing", "image-publishing", "lookup", "cfn-exec")
    ]
    c["ci_roles"] = [
        base + f"role/ambient-release/ambient-release-{action}"
        for action in ("prepare", "plan", "apply", "verify")
    ]
    c["ci_boundaries"] = [
        base + f"policy/ambient-release/ambient-release-{action}-boundary"
        for action in ("prepare", "plan", "apply", "verify")
    ]
    c["path"] = role_path(c["application_boundary_arn"])
    validate_inventory(c)
    regional = f"arn:aws:{{service}}:us-east-1:{account}:"
    patterns = {
        "scheduler_rule_arn": regional.format(service="events")
        + r"rule/amb-sandbox-MultiAgent-[A-Za-z0-9_-]+",
        "queue_arn": regional.format(service="sqs") + r"amb-sandbox-job-execution-queue",
        "task_table_arn": regional.format(service="dynamodb") + r"table/amb-sandbox-job-registry",
        "code_kms_key_arn": regional.format(service="kms")
        + r"key/[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}",
    }
    if any(not isinstance(c[k], str) or not re.fullmatch(p, c[k]) for k, p in patterns.items()):
        raise ValueError("Exact same-account resource identities required")
    c["stacks"] = [
        regional.format(service="cloudformation") + f"stack/{n}/*"
        for n in (
            "CDKToolkit",
            "amb-sandbox",
            "amb-sandbox-MultiAgent",
            "ambient-agent-runtime",
            "ambient-release-commissioning",
        )
    ]
    c["runtime"] = regional.format(service="bedrock-agentcore") + f"runtime/{name}-??????????"
    return c


def validate_inventory(c: dict) -> None:
    base = f"arn:aws:iam::{c['account']}:"
    allowed_roles = set(c["cdk_roles"] + c["ci_roles"] + [c["runtime_role"], c["slr"]])
    pattern = re.escape(base + "role" + c["path"]) + r"[A-Za-z0-9_+=,.@-]+"
    boundary = c["application_boundary_arn"]
    suffix = hashlib.sha256(boundary.encode()).hexdigest()[:10]
    policies = {boundary, c["runtime_boundary"], *c["ci_boundaries"], *AWS_POLICIES}
    policies.update(f"{boundary}-execution-{suffix}-{i}" for i in (1, 2, 3))
    for key in ("role_arns", "policy_arns"):
        values = c[key]
        if (
            not isinstance(values, list)
            or not values
            or not all(isinstance(v, str) for v in values)
            or len(set(values)) != len(values)
        ):
            raise ValueError("Nonempty distinct observed IAM identities required")
    if any(v not in allowed_roles and not re.fullmatch(pattern, v) for v in c["role_arns"]):
        raise ValueError("Role is outside the commissioning namespaces")
    if not set(c["policy_arns"]) <= policies:
        raise ValueError("Unreviewed managed policy")


def reads(c: dict, action: str) -> list[dict]:
    account = c["account"]
    resources = list(c["stacks"])
    actions = "cloudformation:DescribeStacks cloudformation:GetTemplate cloudformation:DescribeChangeSet iam:GetRole"
    resources += [
        f"arn:aws:iam::{account}:role/cdk-hnb659fds-*-role-{account}-us-east-1",
        f"arn:aws:iam::{account}:role{c['path']}*",
        c["runtime_role"],
        c["slr"],
        f"arn:aws:iam::{account}:role/ambient-release/ambient-release-*",
        f"arn:aws:iam::{account}:policy/ambient-release/ambient-release-*-boundary",
    ]
    actions += " cloudformation:ListStackResources iam:ListRolePolicies iam:GetRolePolicy iam:ListAttachedRolePolicies iam:GetPolicy iam:GetPolicyVersion"
    observed = set(c["policy_arns"]) - set(c["ci_boundaries"])
    if action == "apply":
        suffix = hashlib.sha256(c["application_boundary_arn"].encode()).hexdigest()[:10]
        executor_prefix = c["application_boundary_arn"] + f"-execution-{suffix}-"
        observed = {arn for arn in observed if not arn.startswith(executor_prefix)}
        observed.add(executor_prefix + "?")
    resources += sorted(
        observed
        | {
            c["runtime_boundary"],
            "arn:aws:iam::aws:policy/aws-service-role/BedrockAgentCoreRuntimeIdentityServiceRolePolicy",
        }
    )
    if action != "plan":
        actions += " lambda:GetFunctionConfiguration bedrock-agentcore:GetAgentRuntime bedrock-agentcore:GetAgentRuntimeEndpoint"
        names = ("*",) if action == "apply" else ("chat-execution", "job-execution", "scheduler")
        resources += [f"arn:aws:lambda:us-east-1:{account}:function:amb-sandbox-{n}" for n in names]
        resources += [c["runtime"], c["runtime"] + "/runtime-endpoint/DEFAULT"]
    if action in ("apply", "verify"):
        actions += " cloudformation:DescribeStackEvents lambda:GetFunctionConcurrency events:DescribeRule events:ListTargetsByRule"
        resources += [c["scheduler_rule_arn"]]
    if action in ("plan", "apply"):
        actions += " sqs:GetQueueAttributes dynamodb:Scan"
        resources += [c["queue_arn"], c["task_table_arn"]]
    if action == "apply":
        actions += " bedrock-agentcore:UpdateAgentRuntime bedrock-agentcore:DeleteAgentRuntime bedrock-agentcore:UpdateAgentRuntimeEndpoint bedrock-agentcore:DeleteAgentRuntimeEndpoint bedrock-agentcore:TagResource bedrock-agentcore:UntagResource bedrock-agentcore:ListTagsForResource"
    statements = [grant(actions, sorted(set(resources)))]
    if action in ("apply", "verify"):
        statements.append(
            grant(
                "lambda:ListEventSourceMappings",
                "*",
                {"StringEquals": {"aws:RequestedRegion": "us-east-1"}},
            )
        )
    return statements


def storage(c: dict, action: str) -> list[dict]:
    bucket = "arn:aws:s3:::" + c["bucket"]
    objects = [bucket + "/operational-runtime/*.zip"]
    if action in ("plan", "apply"):
        objects += [
            bucket + "/" + "?" * 64 + ".zip",
            bucket + "/ambient-operational-templates/*.json",
        ]
    result = [
        grant("s3:GetObject s3:GetObjectVersion", objects),
        grant("s3:GetEncryptionConfiguration", bucket),
        grant("kms:DescribeKey", c["code_kms_key_arn"]),
    ]
    if action == "plan":
        result += [
            grant("s3:ListBucket s3:GetBucketVersioning", bucket),
            grant("s3:PutObject", objects, {"StringEquals": {"s3:if-none-match": "*"}}),
        ]
    key_actions = "kms:Decrypt" if action == "apply" else "kms:Decrypt kms:GenerateDataKey"
    result.append(
        grant(
            key_actions,
            c["code_kms_key_arn"],
            {
                "StringEquals": {
                    "kms:ViaService": "s3.us-east-1.amazonaws.com",
                    "kms:CallerAccount": c["account"],
                },
                "StringLike": {"kms:EncryptionContext:aws:s3:arn": bucket + "/*"},
            },
        )
    )
    return result


def planning(c: dict) -> list[dict]:
    targets = [c["stacks"][3]]
    prefix = {"StringLike": {"cloudformation:ChangeSetName": "ambient-release-*"}}
    execution = c["cdk_roles"][-1]
    return [
        grant(
            "cloudformation:CreateChangeSet",
            targets,
            {**prefix, "Null": {"cloudformation:RoleArn": "true"}},
        ),
        grant(
            "cloudformation:CreateChangeSet",
            c["stacks"][2],
            {**prefix, "StringEquals": {"cloudformation:RoleArn": execution}},
        ),
        grant(
            "iam:PassRole",
            execution,
            {"StringEquals": {"iam:PassedToService": "cloudformation.amazonaws.com"}},
        ),
    ]


def applying(c: dict) -> list[dict]:
    forwarded_runtime = {
        "StringEquals": {
            "aws:CalledViaFirst": "cloudformation.amazonaws.com",
            "aws:RequestedRegion": "us-east-1",
        },
    }
    runtime_create = {
        **forwarded_runtime,
        "StringEquals": {
            **forwarded_runtime["StringEquals"],
            "aws:RequestTag/aws:cloudformation:logical-id": "Runtime",
            "aws:RequestTag/aws:cloudformation:stack-name": "ambient-agent-runtime",
        },
    }
    result = [
        grant(
            "cloudformation:ExecuteChangeSet",
            [c["stacks"][i] for i in (2, 3)],
            {
                "StringLike": {
                    "cloudformation:ChangeSetName": ["ambient-release-*", "*/ambient-release-*/*"]
                }
            },
        )
    ]
    result += [
        grant(
            "iam:PassRole",
            c["runtime_role"],
            {"StringEquals": {"iam:PassedToService": "bedrock-agentcore.amazonaws.com"}},
        ),
        grant(
            "bedrock-agentcore:CreateAgentRuntime bedrock-agentcore:CreateAgentRuntimeEndpoint bedrock-agentcore:TagResource",
            "*",
            runtime_create,
        ),
        grant("bedrock-agentcore:PassCapacityProvider", "*", forwarded_runtime),
        grant(
            "iam:CreateServiceLinkedRole",
            c["slr"],
            {
                "StringEquals": {
                    "iam:AWSServiceName": "runtime-identity.bedrock-agentcore.amazonaws.com"
                }
            },
        ),
    ]
    identity = (
        f"arn:aws:bedrock-agentcore:us-east-1:{c['account']}:workload-identity-directory/default"
    )
    result.append(
        grant(
            "bedrock-agentcore:CreateWorkloadIdentity bedrock-agentcore:DeleteWorkloadIdentity",
            [identity, identity + "/workload-identity/ambient_cell_agent-*"],
        )
    )
    return result


def build_permissions(config: dict) -> dict[str, dict]:
    """Return four bounded policy documents, without credentials or SDK effects."""
    c = identities(config)
    result = {}
    for action in ("prepare", "plan", "apply", "verify"):
        statements = reads(c, action) + storage(c, action) + immutable_iam(action)
        if action == "plan":
            statements += planning(c)
        if action == "apply":
            statements += applying(c)
        policy = {"Version": "2012-10-17", "Statement": compact(statements)}
        if len(json.dumps(policy, separators=(",", ":"))) > 6144:
            raise ValueError(f"{action} permissions exceed the managed-policy size limit")
        result[action] = policy
    return result


def compact(statements: list[dict]) -> list[dict]:
    """Combine identical scopes without changing their effective grants."""
    grouped = {}
    for statement in statements:
        scope = {k: v for k, v in statement.items() if k != "Action"}
        key = json.dumps(scope, sort_keys=True)
        if key not in grouped:
            grouped[key] = {**scope, "Action": []}
        grouped[key]["Action"].extend(statement["Action"])
    return [{**s, "Action": sorted(set(s["Action"]))} for s in grouped.values()]


def immutable_iam(action: str) -> list[dict]:
    """Deny IAM mutation; apply leaves one exact SLR creation boundary allow."""
    verbs = "Create Delete Update Put Set Attach Detach Tag Untag Add Remove Upload Change Enable Disable Reset Resync Accept Reject Send"
    if action == "apply":
        # The same document is the role's identity policy and permissions boundary.
        # Omitting the broad create deny lets the exact service-linked-role grant
        # below work, while every other IAM create remains outside the boundary.
        verbs = verbs.replace("Create ", "").replace(" Send", "")
    return [
        {
            "Effect": "Deny",
            "Action": [f"iam:{verb}*" for verb in verbs.split()] + ["sts:AssumeRole*"],
            "Resource": "*",
        }
    ]


def executor_policy_documents(account: str, boundary_arn: str) -> dict[str, dict]:
    """Expected existing CDK executor grants; callers must compare actual live IAM."""
    if boundary_arn != f"arn:aws:iam::{account}:policy/ambient-sandbox-application-boundary":
        raise ValueError("Expected the existing application boundary")
    policies = build_policies(account, boundary_arn)["execution_policies"]
    suffix = hashlib.sha256(boundary_arn.encode()).hexdigest()[:10]
    return {
        f"{boundary_arn}-execution-{suffix}-{index}": document
        for index, document in enumerate(policies, 1)
    }
