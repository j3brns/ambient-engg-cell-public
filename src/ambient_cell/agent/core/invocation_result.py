# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Interpret the message stream returned by the tool-calling graph."""

from typing import Any, Dict, List, Optional

from langchain_core.messages import AIMessage, BaseMessage, ToolMessage

from ambient_cell.agent.tools.human_input import HUMAN_INPUT_SENTINEL


def _assistant_text(message: AIMessage) -> str:
    """Read only textual blocks, preserving their original order and separators."""
    if isinstance(message.content, str):
        return message.content
    if isinstance(message.content, list):
        parts = [
            block.get("text", "")
            for block in message.content
            if isinstance(block, dict) and block.get("type") == "text"
        ]
        return "\n".join(part for part in parts if part)
    return ""


class InvocationResult:
    """Read tool traces, human interrupts and final output from one graph result."""

    def __init__(self, messages: List[BaseMessage]):
        self.messages = messages

    def execution_trace(self) -> List[Dict[str, Any]]:
        """Pair tool calls with tool results to form an execution trace."""
        trace: List[Dict[str, Any]] = []
        tool_results: Dict[str, str] = {}
        for msg in self.messages:
            if isinstance(msg, ToolMessage):
                tool_results[msg.tool_call_id] = str(msg.content)

        last_assistant_text = ""
        for msg in self.messages:
            if isinstance(msg, AIMessage):
                assistant_text = _assistant_text(msg)

                if assistant_text:
                    last_assistant_text = assistant_text.strip()

                for call in getattr(msg, "tool_calls", None) or []:
                    name = call.get("name", "unknown")
                    args = call.get("args", {})
                    call_id = call.get("id", "")
                    observation = tool_results.get(call_id, "")
                    trace.append(
                        {
                            "thought": last_assistant_text,
                            "action": name,
                            "action_input": str(args),
                            "observation": str(observation)[:500],
                        }
                    )
        return trace

    def final_output(self) -> str:
        """Return the content of the last tool-call-free AIMessage."""
        for msg in reversed(self.messages):
            if isinstance(msg, AIMessage):
                if getattr(msg, "tool_calls", None):
                    continue
                if isinstance(msg.content, str):
                    return msg.content
                joined = _assistant_text(msg)
                if joined:
                    return joined
        return ""

    def human_input_request(self) -> Optional[str]:
        """If any tool message carries the human-input sentinel, return the question."""
        for msg in self.messages:
            if isinstance(msg, ToolMessage):
                content = str(msg.content)
                if content.startswith(HUMAN_INPUT_SENTINEL):
                    return content[len(HUMAN_INPUT_SENTINEL) :].strip()
        return None
