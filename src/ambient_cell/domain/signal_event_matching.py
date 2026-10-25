# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Deterministic S3 bucket, prefix and suffix matching policy."""


def matches_s3_object(signal: dict, bucket_name: str, object_key: str) -> bool:
    config = signal.get("configuration", {})
    bucket = (config.get("bucketName") or "").strip()
    prefix = (config.get("prefix") or "").strip()
    suffix = (config.get("suffix") or "").strip()
    return bucket == bucket_name and object_key.startswith(prefix) and object_key.endswith(suffix)
