"""Bound the current single-item conversation format without silently losing text."""

import json

from botocore.exceptions import ClientError


class ConversationLimitError(ValueError):
    """The session needs export/rotation before accepting more content."""


MAX_MESSAGES = 16
MAX_MESSAGE_BYTES = 16384


def validate_message_content(content: object) -> None:
    if not isinstance(content, str) or len(content.encode("utf-8")) > MAX_MESSAGE_BYTES:
        raise ConversationLimitError(
            f"Conversation message exceeds {MAX_MESSAGE_BYTES} UTF-8 bytes; start a shorter turn"
        )


def bounded_append(request: dict, *, reserve: int = 0) -> dict:
    """Reject oversize turns and conditionally cap aggregate item growth.

    Existing oversized conversations require explicit export/rotation. This is a
    capacity guard, not a migration to a paginated message store.
    """
    messages = request["ExpressionAttributeValues"][":turn"]
    if not messages or reserve < 0 or len(messages) + reserve > MAX_MESSAGES:
        raise ConversationLimitError("Conversation requires between one and sixteen messages")
    for message in messages:
        validate_message_content(message.get("content"))
        metadata = {key: value for key, value in message.items() if key != "content"}
        if len(json.dumps(metadata, ensure_ascii=False).encode("utf-8")) > 1024:
            raise ConversationLimitError("Conversation message metadata exceeds size limit")
    request = {**request, "ExpressionAttributeValues": dict(request["ExpressionAttributeValues"])}
    request["ExpressionAttributeValues"][":remaining_messages"] = (
        MAX_MESSAGES - len(messages) - reserve
    )
    capacity = "(attribute_not_exists(messages) OR size(messages) <= :remaining_messages)"
    existing = request.get("ConditionExpression")
    request["ConditionExpression"] = f"({existing}) AND {capacity}" if existing else capacity
    return request


def append_messages(table, request: dict, *, reserve: int = 0):
    """Translate the bounded append's capacity conflict into an explicit limit."""
    try:
        return table.update_item(**bounded_append(request, reserve=reserve))
    except ClientError as exc:
        if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
            raise ConversationLimitError(
                "Conversation is full; export it and start a new session"
            ) from exc
        raise
