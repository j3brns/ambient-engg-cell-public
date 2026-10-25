"""Deterministic metadata for supplied text; no filesystem, network or evaluation."""

import hashlib
import json

MAX_TEXT_CHARACTERS = 65_536


def create_text_inspection_tool_func():
    """Create the single-input example used by the configured LangChain tool."""

    def inspect_text(text: str) -> str:
        """Return character, UTF-8 byte, whitespace-word, line counts and SHA-256.

        Lines follow str.splitlines semantics: empty text has zero lines and a
        trailing newline does not add another line. The digest identifies these
        exact UTF-8 bytes; it does not establish authenticity or authorisation.
        """
        if not isinstance(text, str):
            return "Error: Supply text as a string"
        if len(text) > MAX_TEXT_CHARACTERS:
            return f"Error: Text exceeds {MAX_TEXT_CHARACTERS} characters"
        try:
            encoded = text.encode("utf-8")
        except UnicodeEncodeError:
            return "Error: Text must contain valid Unicode characters"
        return json.dumps(
            {
                "characters": len(text),
                "utf8_bytes": len(encoded),
                "words": len(text.split()),
                "lines": len(text.splitlines()),
                "sha256": hashlib.sha256(encoded).hexdigest(),
            },
            sort_keys=True,
        )

    return inspect_text
