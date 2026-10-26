"""Scoped rehearsal IAM candidates, generated offline and subject to AWS validation.

Action selections follow the published provider handlers for the actual sandbox
resource types. Optional VPC/EFS, replicas/import, customer KMS and SMS/analytics
configurations are intentionally outside this first-creation rehearsal.
"""

import hashlib
import json
import re

REGION = "us-east-1"
PREFIX = "amb-sandbox"
MAX_POLICY_CHARACTERS = 6144

# Explicit actions rather than service-wide provisioning grants.
SERVICE_ACTIONS = {
    "s3": """DeleteBucket ListBucket GetBucketLocation GetBucketAcl
        PutBucketAcl GetBucketPolicy PutBucketPolicy DeleteBucketPolicy GetBucketTagging
        PutBucketTagging GetBucketLogging PutBucketLogging GetLifecycleConfiguration
        PutLifecycleConfiguration GetEncryptionConfiguration PutEncryptionConfiguration
        GetBucketPublicAccessBlock PutBucketPublicAccessBlock GetBucketOwnershipControls
        PutBucketOwnershipControls GetBucketCORS PutBucketCORS
        GetBucketVersioning PutBucketVersioning GetBucketNotification PutBucketNotification
        GetBucketWebsite GetBucketObjectLockConfiguration GetAccelerateConfiguration
        GetAnalyticsConfiguration GetMetricsConfiguration GetInventoryConfiguration
        GetReplicationConfiguration GetIntelligentTieringConfiguration""",
    "dynamodb": """CreateTable DescribeTable UpdateTable DeleteTable
        DescribeContinuousBackups UpdateContinuousBackups DescribeTimeToLive UpdateTimeToLive
        DescribeContributorInsights GetResourcePolicy TagResource UntagResource ListTagsOfResource""",
    "sqs": """CreateQueue DeleteQueue GetQueueAttributes SetQueueAttributes GetQueueUrl
        TagQueue UntagQueue ListQueueTags""",
    "sns": """CreateTopic DeleteTopic GetTopicAttributes SetTopicAttributes Subscribe Unsubscribe
        GetSubscriptionAttributes SetSubscriptionAttributes ListSubscriptionsByTopic
        TagResource UntagResource ListTagsForResource GetDataProtectionPolicy""",
    "cognito-idp": """DescribeUserPool UpdateUserPool DeleteUserPool AddCustomAttributes
        SetUserPoolMfaConfig GetUserPoolMfaConfig CreateUserPoolClient DescribeUserPoolClient
        UpdateUserPoolClient DeleteUserPoolClient ListUserPoolClients ListUserPoolClientSecrets
        AdminCreateUser AdminGetUser AdminDeleteUser ListUsers TagResource UntagResource
        ListTagsForResource""",
    "cognito-identity": """DescribeIdentityPool UpdateIdentityPool DeleteIdentityPool
        GetIdentityPoolRoles TagResource UntagResource ListTagsForResource""",
    "lambda": """CreateFunction GetFunction GetFunctionConfiguration UpdateFunctionCode
        UpdateFunctionConfiguration DeleteFunction PutFunctionConcurrency DeleteFunctionConcurrency
        GetFunctionConcurrency AddPermission RemovePermission GetPolicy PublishVersion
        PublishLayerVersion GetLayerVersion DeleteLayerVersion
        GetRuntimeManagementConfig PutRuntimeManagementConfig GetFunctionRecursionConfig
        PutFunctionRecursionConfig TagResource UntagResource ListTags""",
    "logs": """CreateLogGroup DeleteLogGroup PutRetentionPolicy DeleteRetentionPolicy
        PutMetricFilter DeleteMetricFilter DescribeMetricFilters TagResource UntagResource
        ListTagsForResource GetDataProtectionPolicy""",
    "cloudwatch": """PutMetricAlarm DescribeAlarms DeleteAlarms TagResource UntagResource ListTagsForResource""",
    "events": """PutRule DescribeRule DeleteRule PutTargets RemoveTargets ListTargetsByRule
        TagResource UntagResource ListTagsForResource""",
    "ssm": """PutParameter GetParameter GetParameters DeleteParameter AddTagsToResource
        RemoveTagsFromResource ListTagsForResource""",
    "bedrock": """CreateGuardrailVersion GetGuardrail UpdateGuardrail DeleteGuardrail
        TagResource UntagResource ListTagsForResource""",
    "apigateway": "GET POST PUT PATCH DELETE UpdateRestApiPolicy",
}
CLOUDFRONT_ACTIONS = """GetDistribution
    GetDistributionConfig UpdateDistribution DeleteDistribution ListTagsForResource
    TagResource UntagResource GetFunction DescribeFunction UpdateFunction
    PublishFunction DeleteFunction GetOriginAccessControl
    UpdateOriginAccessControl DeleteOriginAccessControl
    GetOriginRequestPolicy UpdateOriginRequestPolicy DeleteOriginRequestPolicy
    GetResponseHeadersPolicy UpdateResponseHeadersPolicy
    DeleteResponseHeadersPolicy"""
GLOBAL_READS = """s3:ListAllMyBuckets dynamodb:ListTables sqs:ListQueues sns:ListTopics
    sns:ListSubscriptions cognito-idp:ListUserPools cognito-identity:ListIdentityPools
    lambda:ListFunctions lambda:ListEventSourceMappings lambda:ListLayerVersions logs:DescribeLogGroups logs:DescribeIndexPolicies
    events:ListRules ssm:DescribeParameters bedrock:ListGuardrails
    cloudfront:ListDistributions cloudfront:ListFunctions cloudfront:ListOriginAccessControls
    cloudfront:ListOriginRequestPolicies cloudfront:ListResponseHeadersPolicies"""
ROLE_READ_WRITE = """GetRole DeleteRole UpdateAssumeRolePolicy UpdateRole UpdateRoleDescription
    PutRolePolicy GetRolePolicy DeleteRolePolicy ListRolePolicies
    ListAttachedRolePolicies TagRole UntagRole"""


def actions(service: str, names: str) -> list[str]:
    return sorted({f"{service}:{name}" for name in names.split()})


def statement(sid: str, permitted: list[str], resources, condition: dict | None = None) -> dict:
    result = {"Sid": sid, "Effect": "Allow", "Action": permitted, "Resource": resources}
    if condition:
        result["Condition"] = condition
    return result


def role_path(boundary_arn: str) -> str:
    """A separate commissioning namespace for this immutable boundary identity."""
    return f"/ambient-sandbox/{hashlib.sha256(boundary_arn.encode()).hexdigest()[:16]}/"


def identifiers(account: str, boundary_arn: str) -> dict:
    if not re.fullmatch(r"[0-9]{12}", account):
        raise ValueError("Expected 12-digit AWS account")
    if not re.fullmatch(rf"arn:aws:iam::{account}:policy/[A-Za-z0-9_+=,.@/-]+", boundary_arn):
        raise ValueError("Boundary must be an exact same-account managed policy ARN")
    policy_path = boundary_arn.split(":policy/", 1)[1]
    parent, separator, name = policy_path.rpartition("/")
    iam_path = f"/{parent}/" if separator else "/"
    if len(name) > 128 or len(iam_path) > 512:
        raise ValueError("Boundary policy name/path exceeds IAM limits")
    local = f"arn:aws:{{service}}:{REGION}:{account}:"
    return {
        "s3": [f"arn:aws:s3:::{PREFIX}-*", f"arn:aws:s3:::{PREFIX}-*/*"],
        "dynamodb": [local.format(service="dynamodb") + f"table/{PREFIX}-*"],
        "sqs": [local.format(service="sqs") + f"{PREFIX}-*"],
        "sns": [local.format(service="sns") + f"{PREFIX}-*"],
        "cognito-idp": [local.format(service="cognito-idp") + "userpool/*"],
        "cognito-identity": [local.format(service="cognito-identity") + "identitypool/*"],
        "lambda": [
            local.format(service="lambda") + f"function:{PREFIX}-*",
            local.format(service="lambda") + f"layer:{PREFIX}-*",
        ],
        "logs": [
            local.format(service="logs") + f"log-group:{PREFIX}-*",
            local.format(service="logs") + f"log-group:/aws/lambda/{PREFIX}-*",
            local.format(service="logs") + f"log-group:/ambient/{PREFIX}*",
            local.format(service="logs") + "log-group:API-Gateway-Execution-Logs_*",
        ],
        "cloudwatch": [local.format(service="cloudwatch") + f"alarm:{PREFIX}-*"],
        "events": [local.format(service="events") + f"rule/{PREFIX}-*"],
        "ssm": [local.format(service="ssm") + f"parameter/{PREFIX}/*"],
        "bedrock": [local.format(service="bedrock") + "guardrail/*"],
        "apigateway": [
            f"arn:aws:apigateway:{REGION}::/{path}"
            for path in (
                "restapis",
                "restapis/*",
                "usageplans",
                "usageplans/*",
                "account",
                "tags/*",
            )
        ],
        "roles": [f"arn:aws:iam::{account}:role{role_path(boundary_arn)}{PREFIX}-*"],
        "cloudfront": [
            f"arn:aws:cloudfront::{account}:{kind}/*"
            for kind in (
                "distribution",
                "function",
                "origin-access-control",
                "origin-request-policy",
                "response-headers-policy",
            )
        ],
        "bootstrap": [
            f"arn:aws:s3:::cdk-hnb659fds-assets-{account}-{REGION}",
            f"arn:aws:s3:::cdk-hnb659fds-assets-{account}-{REGION}/*",
        ],
    }


def iam_statements(account: str, boundary_arn: str, resources: dict) -> list[dict]:
    guarded = {"StringEquals": {"iam:PermissionsBoundary": boundary_arn}}
    return [
        statement(
            "BoundaryRequired",
            ["iam:CreateRole", "iam:PutRolePermissionsBoundary"],
            resources["roles"],
            guarded,
        ),
        statement(
            "BoundedRoleLifecycle",
            actions(
                "iam",
                "DeleteRole UpdateAssumeRolePolicy UpdateRole UpdateRoleDescription PutRolePolicy DeleteRolePolicy",
            ),
            resources["roles"],
            guarded,
        ),
        statement(
            "RoleInspectionAndTags",
            actions(
                "iam",
                "GetRole GetRolePolicy ListRolePolicies ListAttachedRolePolicies TagRole UntagRole",
            ),
            resources["roles"],
        ),
        statement(
            "ApprovedManagedRolePolicies",
            ["iam:AttachRolePolicy", "iam:DetachRolePolicy"],
            resources["roles"],
            {
                "StringEquals": {"iam:PermissionsBoundary": boundary_arn},
                "ArnEquals": {
                    "iam:PolicyARN": [
                        "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole",
                        "arn:aws:iam::aws:policy/service-role/AmazonAPIGatewayPushToCloudWatchLogs",
                    ]
                },
            },
        ),
        statement(
            "PassApplicationRoles",
            ["iam:PassRole"],
            resources["roles"],
            {
                "StringEquals": {
                    "iam:PassedToService": [
                        "lambda.amazonaws.com",
                        "apigateway.amazonaws.com",
                    ]
                }
            },
        ),
        statement(
            "PassCognitoAuthenticatedRole",
            ["iam:PassRole"],
            f"arn:aws:iam::{account}:role{role_path(boundary_arn)}{PREFIX}-ambsandboxAuthenticatedRole*",
        ),
        {
            "Sid": "BoundaryImmutable",
            "Effect": "Deny",
            "Action": [
                "iam:CreatePolicyVersion",
                "iam:DeletePolicy",
                "iam:DeletePolicyVersion",
                "iam:SetDefaultPolicyVersion",
            ],
            "Resource": boundary_arn,
        },
        {
            "Sid": "NoBoundaryRemoval",
            "Effect": "Deny",
            "Action": ["iam:DeleteRolePermissionsBoundary"],
            "Resource": "*",
        },
        {
            "Sid": "NoIamOutsideApplicationRoles",
            "Effect": "Deny",
            "Action": ["iam:*"],
            "NotResource": resources["roles"],
        },
        {
            "Sid": "NoRoleChainingOrModelExecution",
            "Effect": "Deny",
            "Action": [
                "sts:AssumeRole",
                "sts:AssumeRoleWithWebIdentity",
                "sts:AssumeRoleWithSAML",
                "bedrock:Invoke*",
                "bedrock:ApplyGuardrail",
                "bedrock-agentcore:*",
            ],
            "Resource": "*",
        },
    ]


def encryption_statements(account: str, resources: dict) -> list[dict]:
    keys = f"arn:aws:kms:{REGION}:{account}:key/*"
    return [
        statement(
            "DynamoDbManagedKey",
            actions(
                "kms",
                "DescribeKey CreateGrant Decrypt Encrypt GenerateDataKey ReEncryptFrom ReEncryptTo",
            ),
            keys,
            {
                "StringEquals": {"kms:ViaService": f"dynamodb.{REGION}.amazonaws.com"},
                "ForAnyValue:StringEquals": {"kms:ResourceAliases": "alias/aws/dynamodb"},
            },
        ),
        statement(
            "BootstrapS3Decrypt",
            ["kms:Decrypt"],
            keys,
            {
                "StringEquals": {"kms:ViaService": f"s3.{REGION}.amazonaws.com"},
                "StringLike": {"kms:EncryptionContext:aws:s3:arn": resources["bootstrap"]},
            },
        ),
    ]


def execution_statements(account: str, boundary_arn: str) -> list[dict]:
    resources = identifiers(account, boundary_arn)
    result = [
        statement(
            service.replace("-", "") + "Resources",
            actions(service, names),
            resources[service],
            {"StringEquals": {"s3:ResourceAccount": account}} if service == "s3" else None,
        )
        for service, names in SERVICE_ACTIONS.items()
    ]
    # Generated IDs cannot be prefixed. Account/region bounds remain enforced where possible.
    result += [
        statement(
            "SandboxBucketCreate",
            ["s3:CreateBucket"],
            [f"arn:aws:s3:::{PREFIX}-*"],
            {"StringEquals": {"aws:RequestedRegion": REGION}},
        ),
        statement(
            "ReadBootstrapVersion",
            ["ssm:GetParameter", "ssm:GetParameters"],
            f"arn:aws:ssm:{REGION}:{account}:parameter/cdk-bootstrap/hnb659fds/version",
        ),
        statement("ReadDiscovery", GLOBAL_READS.split(), "*"),
        statement(
            "CreateAndConfigureGeneratedIds",
            [
                "cognito-idp:CreateUserPool",
                "cognito-identity:CreateIdentityPool",
                "cognito-identity:SetIdentityPoolRoles",
                "bedrock:CreateGuardrail",
            ],
            "*",
            {"StringEquals": {"aws:RequestedRegion": REGION}},
        ),
        statement(
            "CloudFrontGlobalCreate",
            actions(
                "cloudfront",
                """CreateDistribution CreateFunction CreateOriginAccessControl CreateOriginRequestPolicy CreateResponseHeadersPolicy""",
            ),
            "*",
        ),
        statement(
            "CloudFrontAccountResources",
            actions("cloudfront", CLOUDFRONT_ACTIONS),
            resources["cloudfront"],
        ),
        statement(
            "CreateQueueMapping",
            ["lambda:CreateEventSourceMapping"],
            "*",
            {
                "ArnLike": {"lambda:FunctionArn": resources["lambda"][0]},
                "StringEquals": {"aws:RequestedRegion": REGION},
            },
        ),
        statement(
            "QueueMappingLifecycle",
            actions(
                "lambda", "GetEventSourceMapping UpdateEventSourceMapping DeleteEventSourceMapping"
            ),
            f"arn:aws:lambda:{REGION}:{account}:event-source-mapping:*",
            {"ArnLike": {"lambda:FunctionArn": resources["lambda"][0]}},
        ),
        statement(
            "QueueMappingTags",
            ["lambda:TagResource", "lambda:UntagResource", "lambda:ListTags"],
            f"arn:aws:lambda:{REGION}:{account}:event-source-mapping:*",
        ),
        statement(
            "InvokeCustomResourceHandlers",
            ["lambda:InvokeFunction"],
            [
                f"arn:aws:lambda:{REGION}:{account}:function:{PREFIX}-Custom*",
                f"arn:aws:lambda:{REGION}:{account}:function:{PREFIX}-MultiAgent-Custom*",
            ],
        ),
        statement(
            "DescribeManagedDynamoKey",
            ["kms:DescribeKey"],
            f"arn:aws:kms:{REGION}:{account}:key/*",
            {"ForAnyValue:StringEquals": {"kms:ResourceAliases": "alias/aws/dynamodb"}},
        ),
        statement(
            "ReadBootstrapAssets",
            ["s3:GetObject", "s3:GetObjectVersion", "s3:GetBucketLocation", "s3:ListBucket"],
            resources["bootstrap"],
            {"StringEquals": {"s3:ResourceAccount": account}},
        ),
    ]
    return (
        result
        + encryption_statements(account, resources)
        + iam_statements(account, boundary_arn, resources)
        + [
            statement(
                "ReadPowertoolsLayerVersion",
                ["lambda:GetLayerVersion"],
                f"arn:aws:lambda:{REGION}:017000801446:layer:AWSLambdaPowertoolsPythonV3-python313-x86_64:7",
            )
        ]
    )


def application_boundary(account: str, boundary_arn: str) -> dict:
    resources = identifiers(account, boundary_arn)
    welcome = f"arn:aws:logs:{REGION}:{account}:log-group:/aws/apigateway/welcome"
    logging_role = f"arn:aws:iam::{account}:role{role_path(boundary_arn)}{PREFIX}-MultiAgent-ambsandboxMultiAgentAPICloud*"
    welcome_principal = {"ArnLike": {"aws:PrincipalArn": logging_role}}
    runtime = {
        "dynamodb": "BatchGetItem BatchWriteItem ConditionCheckItem DeleteItem DescribeTable GetItem GetRecords GetShardIterator PutItem Query Scan UpdateItem",
        "sqs": "ChangeMessageVisibility DeleteMessage GetQueueAttributes GetQueueUrl ReceiveMessage SendMessage",
        "s3": "GetBucketLocation GetBucketNotification PutBucketNotification GetBucketPolicy PutBucketPolicy GetObject GetObjectVersion ListBucket ListBucketVersions DeleteObject DeleteObjectVersion PutObject AbortMultipartUpload ListBucketMultipartUploads ListMultipartUploadParts PutObjectTagging PutObjectVersionTagging GetBucketTagging GetBucketVersioning GetBucketAcl GetObjectTagging GetObjectVersionTagging PutObjectAcl PutObjectLegalHold PutObjectRetention GetObjectRetention GetObjectLegalHold GetObjectVersionAcl",
        "lambda": "AddPermission GetPolicy RemovePermission InvokeFunction",
        "logs": "CreateLogGroup CreateLogStream PutLogEvents DescribeLogStreams GetLogEvents FilterLogEvents",
    }
    statements = [
        statement(
            service + "Runtime",
            actions(service, names),
            resources[service],
            {"StringEquals": {"s3:ResourceAccount": account}} if service == "s3" else None,
        )
        for service, names in runtime.items()
    ]
    statements += [
        statement(
            "ReadBootstrapAssets",
            actions(
                "s3",
                "GetObject GetObjectVersion GetBucketLocation GetBucketAcl GetBucketPolicy GetBucketTagging GetBucketVersioning ListBucket ListBucketVersions",
            ),
            resources["bootstrap"],
            {"StringEquals": {"s3:ResourceAccount": account}},
        ),
        statement(
            "FrontendCacheInvalidation",
            ["cloudfront:CreateInvalidation", "cloudfront:GetInvalidation"],
            f"arn:aws:cloudfront::{account}:distribution/*",
        ),
        statement(
            "ApiGatewayWelcomeValidation",
            actions("logs", "CreateLogGroup DescribeLogStreams FilterLogEvents"),
            welcome,
            welcome_principal,
        ),
        statement(
            "ApiGatewayWelcomeStreams",
            actions("logs", "CreateLogStream PutLogEvents GetLogEvents"),
            welcome + ":log-stream:*",
            welcome_principal,
        ),
        statement("LogDiscovery", ["logs:DescribeLogGroups"], "*"),
        {
            "Sid": "NoAdministrativeOrModelAuthority",
            "Effect": "Deny",
            "Action": ["iam:*", "sts:*", "bedrock:*", "bedrock-agentcore:*"],
            "Resource": "*",
        },
    ]
    return {
        "Version": "2012-10-17",
        "Statement": statements + encryption_statements(account, resources),
    }


def split_policies(statements: list[dict]) -> list[dict]:
    policies = []
    current = {"Version": "2012-10-17", "Statement": []}
    for item in statements:
        proposed = {"Version": "2012-10-17", "Statement": [*current["Statement"], item]}
        if len(json.dumps(proposed, separators=(",", ":"))) > MAX_POLICY_CHARACTERS:
            if not current["Statement"]:
                raise ValueError("Single policy statement exceeds managed-policy size")
            policies.append(current)
            current = {"Version": "2012-10-17", "Statement": [item]}
        else:
            current = proposed
    if current["Statement"]:
        if len(json.dumps(current, separators=(",", ":"))) > MAX_POLICY_CHARACTERS:
            raise ValueError("Single policy statement exceeds managed-policy size")
        policies.append(current)
    if len(policies) > 10:
        raise ValueError("Execution-role managed-policy attachment limit exceeded")
    return policies


def build_policies(account: str, boundary_arn: str) -> dict:
    boundary = application_boundary(account, boundary_arn)
    if len(json.dumps(boundary, separators=(",", ":"))) > MAX_POLICY_CHARACTERS:
        raise ValueError("Application boundary exceeds IAM managed-policy size")
    return {
        "execution_policies": split_policies(execution_statements(account, boundary_arn)),
        "application_boundary": boundary,
        "review_notes": [
            "API Gateway's documented logging contract also applies to its account-level welcome validation group: CreateLogGroup/DescribeLogStreams/FilterLogEvents on the exact regional/account group, CreateLogStream/PutLogEvents/GetLogEvents only on its streams, all restricted to the dedicated API logging-role principal. Existing DescribeLogGroups discovery is unchanged. The trace observed only group creation and stream discovery; other actions are a deliberate reviewed contract expansion. No deletion/retention mutation is granted; welcome event read/write and residual retention require account-level ownership.",
            "Cognito authenticated-role PassRole uses a dedicated same-account/path/name pattern without PassedToService; its trust is federated, pool-audience-bound and authenticated-only. This documented exception follows a real denial despite an allowed simulation with supplied Cognito context; CloudTrail did not expose the actual condition context. Live verification remains required. Lambda/API Gateway keep explicit destination-service conditions.",
            "Generated-ID Cognito, Bedrock and CloudFront resources use account/class scopes or explicit create Resource:* exceptions; not suitable for a mixed production account without further scoping.",
            "ReadDiscovery actions require wildcard resources. Global write exceptions are Cognito pool/identity creation and identity-role attachment, Bedrock guardrail creation, CloudFront resource creation, and Lambda event-source mapping creation; no provisioning service wildcard is allowed.",
            "KMS data operations require DynamoDB via-service with alias/aws/dynamodb or bootstrap S3 decrypt context; provisioning may describe the managed DynamoDB key directly. Custom application KMS keys remain excluded.",
            "Lambda event-source mapping create and mutation are constrained to sandbox function ARNs; tag actions require account-scoped generated mapping IDs.",
            "Optional VPC/EFS, replicas/import, custom KMS, Cognito SMS/analytics, S3 metadata tables and provisioned throughput are excluded; do not enable them without policy review. First rehearsal disables API tracing; X-Ray service-linked-role operations are not granted.",
            "IAMRole provider delete handler does not remove PermissionsBoundary; boundary removal remains denied. An update removing/changing it must fail.",
            "Helper S3 cleanup and frontend invalidation are bounded by application boundary and their existing identity policies; no model or IAM authority is permitted.",
            "Candidates require Access Analyzer policy validation, CloudFormation template validation and live bootstrap/deploy/destroy rehearsal; offline tests do not establish complete service-handler permissions.",
        ],
    }
