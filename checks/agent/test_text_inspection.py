"""Observe bounded metadata and the configured example's failure boundary."""

import json

import pytest

from ambient_cell.agent.tools.text_inspection import create_text_inspection_tool_func


def test_known_document_metadata():
    result = json.loads(create_text_inspection_tool_func()("hello world"))
    assert result == {
        "characters": 11,
        "utf8_bytes": 11,
        "words": 2,
        "lines": 1,
        "sha256": "b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9",
    }


@pytest.mark.parametrize(
    ("text", "counts"),
    [("", (0, 0, 0, 0)), ("one\r\ntwo\n", (9, 9, 2, 2)), ("é 🐕", (3, 7, 2, 1))],
)
def test_empty_newline_and_unicode_semantics(text, counts):
    result = json.loads(create_text_inspection_tool_func()(text))
    assert tuple(result[k] for k in ("characters", "utf8_bytes", "words", "lines")) == counts


def test_exact_input_limit_and_bounded_output():
    result = create_text_inspection_tool_func()("🐕" * 65_536)
    assert json.loads(result)["utf8_bytes"] == 262_144
    assert len(result) < 256
    assert create_text_inspection_tool_func()("x" * 65_537).startswith("Error:")


@pytest.mark.parametrize("value", [None, 1, {}, b"text", "\ud800"])
def test_invalid_input_is_an_error_without_echo(value):
    result = create_text_inspection_tool_func()(value)
    assert result.startswith("Error:")
    assert len(result) < 100


def test_code_shaped_input_is_only_text(tmp_path):
    target = tmp_path / "must-not-exist"
    text = f"open({str(target)!r}, 'w').write('executed')"
    result = json.loads(create_text_inspection_tool_func()(text))
    assert result["words"] > 0
    assert not target.exists()
    assert text not in json.dumps(result)
