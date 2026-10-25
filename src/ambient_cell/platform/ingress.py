# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Pure HTTP body decoding shared by authenticated platform ingress owners."""

import json
from typing import Any


class InvalidRequestBody(ValueError):
    """The client supplied malformed JSON or a non-object JSON value."""


def decode_json_object(body: str | bytes | None) -> dict[str, Any]:
    """Decode an object; absent or empty request bodies retain empty-object semantics."""
    if body is None or body == "" or body == b"":
        return {}
    try:
        value = json.loads(body)
    except (ValueError, TypeError) as exc:
        raise InvalidRequestBody("Request body must be a JSON object") from exc
    if not isinstance(value, dict):
        raise InvalidRequestBody("Request body must be a JSON object")
    return value


def validate_signal_body(body: dict[str, Any], *, creating: bool = False) -> dict[str, Any]:
    """Validate signal control fields without coercing consent to automatic execution."""
    for key in ("enabled", "autoExecute"):
        if key in body and not isinstance(body[key], bool):
            raise InvalidRequestBody(f"{key} must be a boolean")
    for key, maximum in (
        ("signalName", 256),
        ("signalType", 64),
        ("agentId", 256),
        ("description", 4096),
    ):
        if key in body:
            value = body[key]
            if not isinstance(value, str) or len(value.encode("utf-8")) > maximum:
                raise InvalidRequestBody(f"{key} must be bounded text")
            if key != "description" and not value.strip():
                raise InvalidRequestBody(f"{key} must not be empty")
        elif creating and key != "description":
            raise InvalidRequestBody(f"Missing required field: {key}")
    _validate_signal_configuration(body)
    return body


def _validate_signal_configuration(body: dict[str, Any]) -> None:
    if "configuration" in body:
        configuration = body["configuration"]
        if not isinstance(configuration, dict):
            raise InvalidRequestBody("configuration must be an object")
        if len(json.dumps(configuration).encode("utf-8")) > 16384:
            raise InvalidRequestBody("configuration exceeds size limit")
        for key in ("bucketName", "prefix", "suffix"):
            if key in configuration:
                if not isinstance(configuration[key], str):
                    raise InvalidRequestBody(f"configuration.{key} must be text")
                configuration[key] = configuration[key].strip()
