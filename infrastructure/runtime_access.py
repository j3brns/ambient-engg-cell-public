"""Pure administrator-owned runtime ceiling and fixed identity contracts."""

import json
import re

FIELDS = {
    "account",
    "region",
    "runtime_name",
    "bucket",
    "code_kms_key_arn",
    "model_id",
    "guardrail_id",
    "guardrail_version",
    "signal_bucket",
    "code_bucket_key_enabled",
}


def runtime_role_arn(account: str, name: str) -> str:
    validate_identity(account, name)
    return f"arn:aws:iam::{account}:role/ambient-agent-runtime/{name}-execution"


def runtime_boundary_arn(account: str, name: str) -> str:
    validate_identity(account, name)
    return f"arn:aws:iam::{account}:policy/ambient-agent-runtime/{name}-boundary"


def validate_identity(account: str, name: str) -> None:
    if not re.fullmatch(r"[0-9]{12}", account) or not re.fullmatch(
        r"[A-Za-z][A-Za-z0-9_]{0,47}", name
    ):
        raise ValueError("Exact runtime account and name required")


def validate_config(config: dict) -> None:
    if not isinstance(config, dict) or set(config) != FIELDS:
        raise ValueError("Exact administrator runtime ceiling settings required")
    validate_identity(config["account"], config["runtime_name"])
    if config["region"] != "us-east-1" or config["model_id"] != "amazon.nova-lite-v1:0":
        raise ValueError("Administrator ceiling requires regional Nova Lite")
    for key in ("bucket", "signal_bucket"):
        if not re.fullmatch(r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", config[key]):
            raise ValueError("Exact runtime buckets required")
    if (
        not re.fullmatch(r"[a-z0-9]{1,64}", config["guardrail_id"])
        or config["guardrail_version"] != "1"
    ):
        raise ValueError("Exact reviewed guardrail version 1 required")
    if type(config["code_bucket_key_enabled"]) is not bool:
        raise ValueError("Explicit bucket key mode required")
    key = config["code_kms_key_arn"]
    if key is None:
        if config["code_bucket_key_enabled"]:
            raise ValueError("Bucket keys require a KMS key")
    elif not re.fullmatch(
        rf"arn:aws:kms:us-east-1:{config['account']}:key/[0-9a-f]{{8}}-(?:[0-9a-f]{{4}}-){{3}}[0-9a-f]{{12}}",
        key,
    ):
        raise ValueError("Exact regional same-account KMS key required")


def runtime_trust(config: dict) -> dict:
    validate_config(config)
    return {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": "sts:AssumeRole",
                "Principal": {"Service": "bedrock-agentcore.amazonaws.com"},
                "Condition": {
                    "StringEquals": {"aws:SourceAccount": config["account"]},
                    "ArnLike": {
                        "aws:SourceArn": f"arn:aws:bedrock-agentcore:{config['region']}:{config['account']}:runtime/{config['runtime_name']}-*"
                    },
                },
            }
        ],
    }


def runtime_ceiling(config: dict) -> dict:
    validate_config(config)
    account, region, runtime_name = (config[k] for k in ("account", "region", "runtime_name"))
    bucket, signal_bucket = config["bucket"], config["signal_bucket"]
    guardrail_version = config["guardrail_version"]
    guardrail_arn = f"arn:aws:bedrock:{region}:{account}:guardrail/{config['guardrail_id']}"
    model_resource_arns = [f"arn:aws:bedrock:{region}::foundation-model/{config['model_id']}"]
    code_kms_key_arn, code_bucket_key_enabled = (
        config["code_kms_key_arn"],
        config["code_bucket_key_enabled"],
    )
    log_prefix = (
        f"arn:aws:logs:{region}:{account}:log-group:"
        f"/aws/bedrock-agentcore/runtimes/{runtime_name}-*"
    )
    policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Sid": "SelectedModel",
                "Effect": "Allow",
                "Action": ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"],
                "Resource": list(model_resource_arns),
                "Condition": {
                    "StringEquals": {
                        "bedrock:GuardrailIdentifier": (f"{guardrail_arn}:{guardrail_version}")
                    }
                },
            },
            {
                "Sid": "SelectedGuardrail",
                "Effect": "Allow",
                "Action": ["bedrock:ApplyGuardrail"],
                "Resource": guardrail_arn,
            },
            {
                "Sid": "RuntimeLogs",
                "Effect": "Allow",
                "Action": [
                    "logs:CreateLogGroup",
                    "logs:CreateLogStream",
                    "logs:DescribeLogStreams",
                    "logs:PutLogEvents",
                ],
                "Resource": [log_prefix, log_prefix + ":*"],
            },
            {
                "Sid": "LogDiscovery",
                "Effect": "Allow",
                "Action": ["logs:DescribeLogGroups"],
                "Resource": "*",
                "Condition": {"StringEquals": {"aws:RequestedRegion": region}},
            },
            {
                "Sid": "RuntimeMetrics",
                "Effect": "Allow",
                "Action": ["cloudwatch:PutMetricData"],
                "Resource": "*",
                "Condition": {"StringEquals": {"cloudwatch:namespace": "bedrock-agentcore"}},
            },
            {
                "Sid": "ReadRuntimeArtifact",
                "Effect": "Allow",
                "Action": ["s3:GetObjectVersion"],
                "Resource": f"arn:aws:s3:::{bucket}/operational-runtime/*.zip",
                "Condition": {
                    "StringEquals": {
                        "s3:ResourceAccount": account,
                    }
                },
            },
            {
                "Sid": "ListSignalUploads",
                "Effect": "Allow",
                "Action": ["s3:ListBucket"],
                "Resource": f"arn:aws:s3:::{signal_bucket}",
                "Condition": {"StringEquals": {"s3:ResourceAccount": account}},
            },
            {
                "Sid": "ReadSignalUploads",
                "Effect": "Allow",
                "Action": ["s3:GetObject"],
                "Resource": f"arn:aws:s3:::{signal_bucket}/*",
                "Condition": {"StringEquals": {"s3:ResourceAccount": account}},
            },
            {
                "Sid": "NoAdministrationOrChaining",
                "Effect": "Deny",
                "Action": ["iam:*", "sts:*", "bedrock-agentcore:*"],
                "Resource": "*",
            },
        ],
    }

    if code_kms_key_arn:
        context = f"arn:aws:s3:::{bucket}"
        if not code_bucket_key_enabled:
            context += "/operational-runtime/*.zip"
        policy["Statement"].append(
            {
                "Sid": "DecryptRuntimeArtifact",
                "Effect": "Allow",
                "Action": ["kms:Decrypt"],
                "Resource": code_kms_key_arn,
                "Condition": {
                    "StringEquals": {
                        "kms:ViaService": f"s3.{region}.amazonaws.com",
                        "kms:CallerAccount": account,
                    }
                },
            }
        )
    if code_kms_key_arn:
        operator = "StringEquals" if code_bucket_key_enabled else "StringLike"
        policy["Statement"][-1]["Condition"].setdefault(operator, {})[
            "kms:EncryptionContext:aws:s3:arn"
        ] = context
    if len(json.dumps(policy, separators=(",", ":"))) > 6144:
        raise ValueError("Runtime boundary exceeds IAM managed-policy size")
    return policy
