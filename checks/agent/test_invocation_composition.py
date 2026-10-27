# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Offline orchestration contracts across context and result composition."""

from copy import deepcopy
from unittest.mock import Mock

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

import ambient_cell.agent.core.agent_core as agent_core
from ambient_cell.agent.core.execution_control import current_execution_state
from ambient_cell.agent.core.invocation_result import InvocationResult
from ambient_cell.agent.tools.human_input import HUMAN_INPUT_SENTINEL


@pytest.fixture
def agent_factory(monkeypatch):
    config = {
        "aws": {
            "bedrock": {
                "model_id": "fake",
                "region_name": "us-east-1",
                "guardrail_id": "fake",
                "guardrail_version": "1",
            }
        },
        "prompts": {"system_template": "test"},
        "agent": {"max_iterations": 7},
        "execution": {},
    }

    def make(messages=None, execution=None):
        settings = deepcopy(config)
        settings["execution"] = execution or {}
        graph = Mock()
        graph.invoke.return_value = {"messages": messages or [AIMessage(content="Done")]}
        monkeypatch.setattr(agent_core, "load_config", lambda config_path=None: settings)
        monkeypatch.setattr(agent_core, "ChatBedrock", Mock())
        monkeypatch.setattr(agent_core, "create_tools_from_config", lambda config=None: ([], None))
        monkeypatch.setattr(agent_core, "create_agent", lambda **kwargs: graph)
        return agent_core.Agent(), graph

    return make


def test_completed_turn_binds_state_saves_history_and_resets_context(agent_factory):
    agent, graph = agent_factory()
    observed = []

    def run(payload, config):
        observed.append(current_execution_state.get())
        assert config == {"recursion_limit": 14}
        assert payload["messages"] == [HumanMessage(content="Hello")]
        return {"messages": [AIMessage(content="Done")]}

    graph.invoke.side_effect = run
    previous = current_execution_state.get()
    response = agent.invoke({"prompt": "Hello", "session_id": "s", "job_id": "j"})
    assert response["status"] == "completed"
    assert response["result"] == "Done"
    assert response["session_id"] == "s" and response["job_id"] == "j"
    assert observed == [agent.session_states["s"]]
    assert current_execution_state.get() is previous
    assert [(m["type"], m["content"]) for m in agent.session_conversations["s"]] == [
        ("human", "Hello"),
        ("ai", "Done"),
    ]


def test_interrupt_preserves_question_trace_and_numeric_continuation(agent_factory):
    question = "1. Read summary\n2. Inspect details"
    messages = [
        AIMessage(
            content="Clarify",
            tool_calls=[{"name": "ask_human", "args": {"question": question}, "id": "call"}],
        ),
        ToolMessage(content=HUMAN_INPUT_SENTINEL + question, tool_call_id="call"),
    ]
    agent, graph = agent_factory(messages)
    response = agent.invoke({"prompt": "Review", "session_id": "s"})
    assert response["status"] == "interrupted"
    assert response["question"] == question
    assert response["execution_trace"][0]["action"] == "ask_human"
    assert agent.session_conversations["s"][-1]["content"] == question
    graph.invoke.return_value = {"messages": [AIMessage(content="Details")]}
    resumed = agent.invoke(
        {"prompt": "Review", "session_id": "s", "human_response": "2", "original_prompt": "Review"}
    )
    assert resumed["result"] == "Details"
    assert agent.session_states["s"].current_focus == "Inspect details"
    incoming = graph.invoke.call_args.args[0]["messages"][-1].content
    assert question in incoming and "The human responded with: '2'" in incoming
    assert "CURRENT FOCUS: Inspect details" in incoming


def test_circuit_breaker_blocks_third_identical_request_without_graph_call(agent_factory):
    agent, graph = agent_factory()
    assert agent.invoke({"prompt": "Same"})["status"] == "completed"
    assert agent.invoke({"prompt": "Same"})["status"] == "completed"
    response = agent.invoke({"prompt": "Same"})
    assert response["circuit_breaker_blocked"] is True
    assert graph.invoke.call_count == 2


def test_loop_detector_reuses_prior_result_independently_of_circuit_breaker(agent_factory):
    agent, graph = agent_factory(
        execution={
            "loop_detector": {"max_identical_actions": 2},
            "circuit_breaker": {"max_calls": 100},
        }
    )
    agent.invoke({"prompt": "Same"})
    response = agent.invoke({"prompt": "Same"})
    assert response["loop_detected"] is True
    assert response["status"] == "completed" and response["result"] == "Done"
    assert graph.invoke.call_count == 1


def test_bounded_session_caches_evict_and_recreate_together(agent_factory):
    agent, _ = agent_factory(execution={"session_cache": {"max_sessions": 1, "ttl_seconds": 5}})
    agent._ensure_session("first")
    original = agent.session_states["first"]
    agent._ensure_session("second")
    caches = [
        agent.session_conversations,
        agent.session_states,
        agent.session_loop_detectors,
        agent.session_circuit_breakers,
    ]
    assert all(list(cache) == ["second"] and cache.ttl == 5 for cache in caches)
    agent._ensure_session("first")
    assert agent.session_states["first"] is not original
    assert all(list(cache) == ["first"] for cache in caches)


def test_graph_failure_is_sanitized_and_context_is_restored(agent_factory, caplog):
    agent, graph = agent_factory()
    graph.invoke.side_effect = RuntimeError("private backend detail")
    previous = current_execution_state.get()
    response = agent.invoke({"prompt": "Hello"})
    assert response["status"] == "error"
    assert response["error"] == "An internal error occurred."
    assert response["execution_trace"] == []
    assert current_execution_state.get() is previous
    assert all("private backend detail" not in repr(record.__dict__) for record in caplog.records)
    assert any(getattr(record, "error", None) == "RuntimeError" for record in caplog.records)


def test_result_composition_preserves_multiblock_text_and_trace_truncation():
    messages = [
        AIMessage(
            content=[{"type": "text", "text": "Thought"}],
            tool_calls=[{"name": "read", "args": {"query": "file"}, "id": "call"}],
        ),
        ToolMessage(content="x" * 600, tool_call_id="call"),
        AIMessage(content=[{"type": "text", "text": "First"}, {"type": "text", "text": "Second"}]),
    ]
    result = InvocationResult(messages)
    assert result.final_output() == "First\nSecond"
    assert result.execution_trace() == [
        {
            "thought": "Thought",
            "action": "read",
            "action_input": "{'query': 'file'}",
            "observation": "x" * 500,
        }
    ]
    assert result.human_input_request() is None


def test_runtime_entrypoint_initializes_once_and_reuses_agent(monkeypatch):
    instance = Mock()
    instance.invoke.return_value = {"status": "completed"}
    constructor = Mock(return_value=instance)
    monkeypatch.setattr(agent_core, "agent", None)
    monkeypatch.setattr(agent_core, "Agent", constructor)
    agent_core.invoke({"prompt": "one"})
    agent_core.invoke({"prompt": "two"})
    constructor.assert_called_once_with()
    assert instance.invoke.call_count == 2
