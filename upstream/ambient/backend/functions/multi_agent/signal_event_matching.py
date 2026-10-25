# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""S3 signal lookup and matching, independent of handler orchestration."""

from boto3.dynamodb.conditions import Key


def find_matching_signals(table, bucket_name, object_key):
    """Read every GSI page, including pages with no post-filter matches."""
    matches = []
    start_key = None
    while True:
        response = table.query(
            IndexName="bucketName-signalId-index",
            KeyConditionExpression=Key("bucketName").eq(bucket_name),
            FilterExpression="signalType = :type AND enabled = :enabled",
            ExpressionAttributeValues={":type": "s3_file_upload", ":enabled": True},
            **({"ExclusiveStartKey": start_key} if start_key else {}),
        )
        for signal in response.get("Items", []):
            config = signal.get("configuration", {})
            bucket = (config.get("bucketName") or "").strip()
            prefix = (config.get("prefix") or "").strip()
            suffix = (config.get("suffix") or "").strip()
            if (
                bucket == bucket_name
                and object_key.startswith(prefix)
                and object_key.endswith(suffix)
            ):
                matches.append(signal)
        start_key = response.get("LastEvaluatedKey")
        if not start_key:
            return matches
