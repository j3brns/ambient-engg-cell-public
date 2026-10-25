# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""S3 notification rules and Lambda invocation permissions for signals."""

from typing import Any, Callable, Dict, Optional

from aws_lambda_powertools import Logger
from botocore.exceptions import ClientError

logger = Logger(service="signal-management", level="INFO")


class S3SignalNotifications:
    def __init__(
        self,
        dynamodb,
        s3_client,
        lambda_client,
        signals_table,
        processor_function_name,
        region,
        account_id_provider: Callable[[], str],
    ):
        self.dynamodb = dynamodb
        self.s3_client = s3_client
        self.lambda_client = lambda_client
        self.signals_table = signals_table
        self.processor_function_name = processor_function_name
        self.region = region
        self.account_id_provider = account_id_provider

    def create_s3_trigger(self, signal: Dict[str, Any]) -> None:
        """Create S3 bucket notification to trigger Lambda for S3 file upload signals"""
        if signal["signalType"] != "s3_file_upload":
            return
        bucket_name, prefix, suffix = self._signal_filter(signal)
        if not bucket_name:
            raise ValueError("S3 signal requires a bucket")
        if not self.processor_function_name:
            raise RuntimeError("SIGNAL_PROCESSOR_FUNCTION_NAME not set")
        # Required identity failures must reach the caller before permission work.
        account_id = self.account_id_provider()
        try:
            self._log_bucket_region(bucket_name)
            lambda_arn = (
                f"arn:aws:lambda:{self.region}:{account_id}:function:{self.processor_function_name}"
            )
            if not self._allow_s3_invoke(signal["signalId"], bucket_name, account_id):
                raise RuntimeError("S3 invocation permission was not installed")
            notification_config = self._load_notification_config(bucket_name)
            if notification_config is None:
                raise RuntimeError("S3 notification configuration unavailable")
            lambda_configs = notification_config.get("LambdaFunctionConfigurations", [])
            own_id = f"signal-{signal['signalId']}"
            new_config = self._notification_rule(own_id, lambda_arn, prefix, suffix)
            lambda_configs = [c for c in lambda_configs if c.get("Id") != own_id]
            lambda_configs = self._drop_orphan_signal_rules(lambda_configs)
            conflicting = self._find_conflicting_rule(
                lambda_configs,
                new_events=new_config["Events"],
                new_prefix=prefix,
                new_suffix=suffix,
            )
            if conflicting is not None:
                existing_prefix, existing_suffix = self._extract_filter(conflicting)
                if not (prefix.startswith(existing_prefix) and suffix.endswith(existing_suffix)):
                    raise ValueError(
                        "Overlapping S3 rule does not cover this signal; reconcile notification filters"
                    )
                logger.warning(
                    "S3 filter overlap with an existing live signal; "
                    "relying on that rule + in-code filter instead of "
                    "installing a dedicated rule for this signal",
                    extra={
                        "signal_id": signal["signalId"],
                        "bucket_name": bucket_name,
                        "conflicting_rule_id": conflicting.get("Id"),
                        "new_prefix": prefix or None,
                        "new_suffix": suffix or None,
                    },
                )
                notification_config["LambdaFunctionConfigurations"] = lambda_configs
                self.s3_client.put_bucket_notification_configuration(
                    Bucket=bucket_name, NotificationConfiguration=notification_config
                )
                return
            lambda_configs.append(new_config)
            notification_config["LambdaFunctionConfigurations"] = lambda_configs
            self.s3_client.put_bucket_notification_configuration(
                Bucket=bucket_name, NotificationConfiguration=notification_config
            )
            logger.info(
                "S3 trigger created",
                extra={"signal_id": signal["signalId"], "bucket_name": bucket_name},
            )
        except ClientError as e:
            self._log_creation_error(e, bucket_name, signal)
            raise
        except Exception as e:
            logger.error(
                "S3 trigger creation failed",
                extra={"error_type": type(e).__name__, "signal_id": signal["signalId"]},
            )
            raise

    def _signal_filter(self, signal):
        configuration = signal.get("configuration", {})
        bucket_name = configuration.get("bucketName")
        prefix = configuration.get("prefix", "")
        suffix = configuration.get("suffix", "")
        if isinstance(bucket_name, str):
            bucket_name = bucket_name.strip()
        if isinstance(prefix, str):
            prefix = prefix.strip()
        if isinstance(suffix, str):
            suffix = suffix.strip()
        return bucket_name, prefix, suffix

    def _log_bucket_region(self, bucket_name):
        try:
            bucket_location = self.s3_client.get_bucket_location(Bucket=bucket_name)
            bucket_region = bucket_location.get("LocationConstraint") or "us-east-1"
        except ClientError as e:
            logger.warning(
                "Bucket location lookup failed (continuing)",
                extra={"error_type": type(e).__name__, "bucket_name": bucket_name},
            )
            bucket_region = "unknown"
        if bucket_region != "unknown" and bucket_region != self.region:
            logger.info(
                "Bucket and Lambda region mismatch",
                extra={
                    "bucket_region": bucket_region,
                    "lambda_region": self.region,
                    "bucket_name": bucket_name,
                },
            )

    def _allow_s3_invoke(self, signal_id, bucket_name, account_id):
        statement_id = f"s3-invoke-signal-{signal_id}"
        try:
            self.lambda_client.add_permission(
                FunctionName=self.processor_function_name,
                StatementId=statement_id,
                Action="lambda:InvokeFunction",
                Principal="s3.amazonaws.com",
                SourceArn=f"arn:aws:s3:::{bucket_name}",
                SourceAccount=account_id,
            )
            logger.info("Lambda permission added for S3", extra={"bucket_name": bucket_name})
        except self.lambda_client.exceptions.ResourceConflictException:
            logger.info("Lambda permission already exists", extra={"statement_id": statement_id})
        except Exception as e:
            logger.error(
                "Lambda permission addition failed", extra={"error_type": type(e).__name__}
            )
            return False
        return True

    def _load_notification_config(self, bucket_name):
        try:
            notification_config = self.s3_client.get_bucket_notification_configuration(
                Bucket=bucket_name
            )
            notification_config.pop("ResponseMetadata", None)
        except ClientError as e:
            if e.response["Error"]["Code"] == "NoSuchBucket":
                logger.error("Bucket does not exist", extra={"bucket_name": bucket_name})
                return None
            raise
        return notification_config

    def _notification_rule(self, own_id, lambda_arn, prefix, suffix):
        new_config = {
            "Id": own_id,
            "LambdaFunctionArn": lambda_arn,
            "Events": ["s3:ObjectCreated:*"],
        }
        filter_rules = []
        if prefix:
            filter_rules.append({"Name": "prefix", "Value": prefix})
        if suffix:
            filter_rules.append({"Name": "suffix", "Value": suffix})
        if filter_rules:
            new_config["Filter"] = {"Key": {"FilterRules": filter_rules}}
        return new_config

    def _log_creation_error(self, e, bucket_name, signal):
        error_code = e.response["Error"]["Code"]
        if error_code == "AccessDenied":
            logger.error(
                "Access denied when configuring S3 bucket; "
                "Lambda needs s3:PutBucketNotification on this bucket",
                extra={"bucket_name": bucket_name, "signal_id": signal["signalId"]},
            )
        elif error_code == "InvalidArgument" and "Configurations overlap" in str(e):
            logger.warning(
                "S3 rejected notification config due to overlapping rule; "
                "skipping dedicated rule for this signal",
                extra={
                    "bucket_name": bucket_name,
                    "signal_id": signal["signalId"],
                },
            )
        else:
            logger.error(
                "S3 trigger creation failed",
                extra={"error_type": type(e).__name__, "signal_id": signal["signalId"]},
            )

    def _drop_orphan_signal_rules(self, lambda_configs: list) -> list:
        """Filter out notification rules whose signal is gone from DynamoDB.
        A prior failed `create_signal` attempt (for instance, an S3 overlap
        error before this change) can leave a notification rule on the
        bucket whose companion DynamoDB row was rolled back or never
        created. Those rules fire into a signal row that does not exist,
        producing silent no-ops, and they also block new overlapping
        signals via `_find_conflicting_rule`. Purging them before the
        overlap check keeps the bucket's notification config truthful.
        """
        if not lambda_configs:
            return lambda_configs
        signals_table = self.dynamodb.Table(self.signals_table)
        kept: list = []
        for rule in lambda_configs:
            rule_id = rule.get("Id", "")
            if not rule_id.startswith("signal-"):
                kept.append(rule)
                continue
            candidate_signal_id = rule_id[len("signal-") :]
            try:
                resp = signals_table.get_item(Key={"signalId": candidate_signal_id})
            except ClientError as exc:
                logger.warning(
                    "Orphan check DynamoDB read failed; keeping rule",
                    extra={"rule_id": rule_id, "error_type": type(exc).__name__},
                )
                kept.append(rule)
                continue
            if "Item" in resp:
                kept.append(rule)
            else:
                logger.info(
                    "Dropping orphan S3 notification rule (signal not in DynamoDB)",
                    extra={"rule_id": rule_id},
                )
        return kept

    def _find_conflicting_rule(
        self,
        lambda_configs: list,
        new_events: list,
        new_prefix: str,
        new_suffix: str,
    ) -> Optional[dict]:
        """Return the first existing rule whose filter overlaps with ours.
        S3's overlap rules, summarised:
        - Two rules on the same event type with no filter both apply to every
          object, so they overlap.
        - A rule with no filter is a superset of any filtered rule on the same
          event type.
        - Prefix A overlaps prefix B if one is a string-prefix of the other.
        - Suffix handling is analogous.
        """
        for rule in lambda_configs:
            existing_events = set(rule.get("Events", []))
            proposed_events = set(new_events)
            if existing_events.isdisjoint(proposed_events):
                continue
            existing_prefix, existing_suffix = self._extract_filter(rule)
            if self._filters_overlap(existing_prefix, existing_suffix, new_prefix, new_suffix):
                return rule
        return None

    def _extract_filter(self, rule: dict) -> tuple:
        """Pull (prefix, suffix) out of an S3 NotificationConfiguration rule."""
        filter_spec = rule.get("Filter") or {}
        key_spec = filter_spec.get("Key") or {}
        prefix_val = ""
        suffix_val = ""
        for fr in key_spec.get("FilterRules", []) or []:
            name = (fr.get("Name") or "").lower()
            if name == "prefix":
                prefix_val = fr.get("Value") or ""
            elif name == "suffix":
                suffix_val = fr.get("Value") or ""
        return prefix_val, suffix_val

    def _filters_overlap(self, a_prefix: str, a_suffix: str, b_prefix: str, b_suffix: str) -> bool:
        """Return True when two (prefix, suffix) filters could match the same key.
        Conservative: any ambiguity returns True so we degrade gracefully
        rather than let S3 reject the whole notification config.
        """
        prefix_overlap = (
            not a_prefix
            or not b_prefix
            or a_prefix.startswith(b_prefix)
            or b_prefix.startswith(a_prefix)
        )
        suffix_overlap = (
            not a_suffix
            or not b_suffix
            or a_suffix.endswith(b_suffix)
            or b_suffix.endswith(a_suffix)
        )
        return prefix_overlap and suffix_overlap

    def delete_s3_trigger(self, signal_id: str, bucket_name: Optional[str]) -> None:
        """Delete S3 bucket notification for a signal"""
        try:
            if isinstance(bucket_name, str):
                bucket_name = bucket_name.strip()
            if not bucket_name:
                logger.warning("No bucket name provided", extra={"signal_id": signal_id})
                return
            try:
                notification_config = self.s3_client.get_bucket_notification_configuration(
                    Bucket=bucket_name
                )
                notification_config.pop("ResponseMetadata", None)
            except ClientError as e:
                if e.response["Error"]["Code"] == "NoSuchBucket":
                    logger.warning("Bucket does not exist", extra={"bucket_name": bucket_name})
                    return
                raise
            lambda_configs = notification_config.get("LambdaFunctionConfigurations", [])
            original_count = len(lambda_configs)
            lambda_configs = [c for c in lambda_configs if c.get("Id") != f"signal-{signal_id}"]
            if len(lambda_configs) == original_count:
                logger.info("No S3 trigger found", extra={"signal_id": signal_id})
            else:
                notification_config["LambdaFunctionConfigurations"] = lambda_configs
                self.s3_client.put_bucket_notification_configuration(
                    Bucket=bucket_name, NotificationConfiguration=notification_config
                )
                logger.info(
                    "S3 trigger deleted",
                    extra={"signal_id": signal_id, "bucket_name": bucket_name},
                )
            statement_id = f"s3-invoke-signal-{signal_id}"
            try:
                self.lambda_client.remove_permission(
                    FunctionName=self.processor_function_name, StatementId=statement_id
                )
                logger.info("Lambda permission removed", extra={"statement_id": statement_id})
            except self.lambda_client.exceptions.ResourceNotFoundException:
                logger.info("Lambda permission not found", extra={"statement_id": statement_id})
            except Exception as e:
                logger.error(
                    "Lambda permission removal failed", extra={"error_type": type(e).__name__}
                )
                raise
        except ClientError as e:
            logger.error("S3 trigger deletion failed", extra={"error_type": type(e).__name__})
            raise
        except Exception as e:
            logger.error("S3 trigger deletion failed", extra={"error_type": type(e).__name__})
            raise
