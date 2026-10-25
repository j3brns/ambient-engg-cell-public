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
