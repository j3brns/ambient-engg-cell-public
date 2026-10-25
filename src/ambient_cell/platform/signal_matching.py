# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""S3 signal lookup and matching, independent of handler orchestration."""

from boto3.dynamodb.conditions import Key

from ambient_cell.domain.signal_event_matching import matches_s3_object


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
            current = table.get_item(Key={"signalId": signal["signalId"]}, ConsistentRead=True).get(
                "Item"
            )
            if (
                current
                and isinstance(current.get("enabled"), bool)
                and current["enabled"]
                and current.get("provisioningState", "active") == "active"
                and matches_s3_object(current, bucket_name, object_key)
            ):
                matches.append(current)
        start_key = response.get("LastEvaluatedKey")
        if not start_key:
            return matches
