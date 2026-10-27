"""Runtime settings bind the discovered S3 encryption key without provisioning it."""

import re


def validate_encryption(value: dict, account: str, region: str) -> None:
    if (
        not isinstance(value, dict)
        or set(value) != {"algorithm", "key_arn", "key_manager", "bucket_key_enabled"}
        or type(value["bucket_key_enabled"]) is not bool
    ):
        raise ValueError("Invalid runtime code encryption snapshot")
    if value["algorithm"] == "AES256":
        if (
            value["key_arn"] is not None
            or value["key_manager"] is not None
            or value["bucket_key_enabled"]
        ):
            raise ValueError("Invalid S3-managed encryption settings")
    elif value["algorithm"] == "aws:kms":
        if (
            value["key_manager"] != "AWS"
            or not isinstance(value["key_arn"], str)
            or not re.fullmatch(
                rf"arn:aws:kms:{region}:{account}:key/[0-9a-f]{{8}}-(?:[0-9a-f]{{4}}-){{3}}[0-9a-f]{{12}}",
                value["key_arn"],
            )
        ):
            raise ValueError("Runtime code requires the exact regional AWS-managed S3 key")
    else:
        raise ValueError("Unsupported runtime code encryption")


def discover_encryption(bucket: str, config: dict, clients) -> dict:
    rules = clients("s3").get_bucket_encryption(
        Bucket=bucket, ExpectedBucketOwner=config["account"]
    )["ServerSideEncryptionConfiguration"]["Rules"]
    if len(rules) != 1:
        raise ValueError("Expected one bootstrap bucket encryption rule")
    rule = rules[0]
    default = rule["ApplyServerSideEncryptionByDefault"]
    result = {
        "algorithm": default["SSEAlgorithm"],
        "key_arn": None,
        "key_manager": None,
        "bucket_key_enabled": rule.get("BucketKeyEnabled", False),
    }
    if result["algorithm"] == "aws:kms":
        metadata = clients("kms").describe_key(KeyId="alias/aws/s3")["KeyMetadata"]
        if (
            metadata.get("KeyState") != "Enabled"
            or metadata.get("KeyUsage") != "ENCRYPT_DECRYPT"
            or default.get("KMSMasterKeyID")
            not in (None, "alias/aws/s3", metadata["Arn"], metadata["KeyId"])
        ):
            raise ValueError("Bootstrap encryption does not use the enabled AWS-managed S3 key")
        result.update(key_arn=metadata["Arn"], key_manager=metadata["KeyManager"])
    validate_encryption(result, config["account"], config["region"])
    return result


def runtime_settings(config: dict, runtime: dict) -> dict:
    encryption = runtime["code_encryption"]
    validate_encryption(encryption, config["account"], config["region"])
    return {
        "account": config["account"],
        "region": config["region"],
        "runtime_name": config["runtime_name"],
        "model_id": config["model_id"],
        "model_resource_arns": [
            f"arn:aws:bedrock:us-east-1::foundation-model/{config['model_id']}"
        ],
        "guardrail_id": config["guardrail_id"],
        "guardrail_version": config["guardrail_version"],
        "signal_bucket": runtime["signal_bucket"],
        "code_kms_key_arn": encryption["key_arn"],
        "code_bucket_key_enabled": encryption["bucket_key_enabled"],
    }


def verify_object_encryption(head: dict, expected: dict) -> None:
    if (
        head.get("ServerSideEncryption") != expected["algorithm"]
        or head.get("SSEKMSKeyId") != expected["key_arn"]
        or head.get("BucketKeyEnabled", False) != expected["bucket_key_enabled"]
    ):
        raise ValueError("Runtime code object encryption differs from reviewed settings")
