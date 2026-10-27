# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""
Agent orchestrator built on `langchain.agents.create_agent`
(LangGraph-compiled tool-calling agent).

Responsibilities:
- Maintain per-session conversation history, ExecutionState, and
  LoopDetector inside a bounded TTL cache.
- Build the messages list for each invocation (history + current turn
  decorated with execution context and any S3 trigger info).
- Run the LangGraph agent under a recursion limit.
- Return exactly one of:
    {"status": "completed",   "result": <text>, ...}
    {"status": "interrupted", "question": <text>, ...}
    {"status": "error",       "error":  <text>, ...}
"""

import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from bedrock_agentcore import BedrockAgentCoreApp
from cachetools import TTLCache
from langchain.agents import create_agent
from langchain_aws import ChatBedrock
from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
)

from ambient_cell.agent.core.execution_control import (
    CircuitBreaker,
    ExecutionState,
    LoopDetector,
    current_execution_state,
)
from ambient_cell.agent.core.invocation_context import (
    build_execution_context_block,
    format_continuation,
)
from ambient_cell.agent.core.invocation_result import InvocationResult
from ambient_cell.agent.core.tool_factory import create_tools_from_config, load_config

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Explicit, documented opt-out for running without a guardrail (e.g. local
# development before a guardrail exists yet). Anything other than this
# exact value is treated as "not set" - so a blank/unset env var never
# accidentally satisfies the check.
ALLOW_UNGUARDED_ENV_VAR = "ALLOW_UNGUARDED_AGENT"
ALLOW_UNGUARDED_ENV_VALUE = "true"


class GuardrailNotConfiguredError(RuntimeError):
    """Raised when no Bedrock Guardrail is configured and the explicit
    local-dev opt-out env var is not set.

    Uploaded-file content and signal metadata are untrusted, model-facing
    input (see `build_execution_context_block`); without a guardrail's
    PROMPT_ATTACK filter, nothing evaluates that input for prompt
    injection before it reaches the model. Failing closed here means a
    misconfigured deploy never *silently* runs unguarded.
    """


def resolve_chat_bedrock_kwargs(
    bedrock_cfg: Dict[str, Any],
    env: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Build the kwargs passed to `ChatBedrock(**kwargs)`, deciding whether
    a Bedrock Guardrail is attached.

    Pulled out of `Agent.__init__` as a pure function (no LangChain/AWS
    calls) so the fail-closed behaviour is unit-testable without needing
    to construct a full agent graph or real AWS credentials.

    :raises GuardrailNotConfiguredError: guardrail_id/guardrail_version
        are missing and the ALLOW_UNGUARDED_AGENT opt-out is not set.
    """
    env = os.environ if env is None else env
    guardrail_id = bedrock_cfg.get("guardrail_id")
    guardrail_version = bedrock_cfg.get("guardrail_version")

    chat_bedrock_kwargs: Dict[str, Any] = {
        "model_id": bedrock_cfg["model_id"],
        "region_name": bedrock_cfg["region_name"],
    }
    if "max_tokens" in bedrock_cfg:
        maximum = bedrock_cfg["max_tokens"]
        if type(maximum) is not int or not 1 <= maximum <= 4096:
            raise ValueError("max_tokens must be an integer between 1 and 4096")
        chat_bedrock_kwargs["max_tokens"] = maximum
    if guardrail_id and guardrail_version:
        # Applies the CDK-managed Bedrock Guardrail (prompt-attack +
        # harmful-content filters) to every invocation. Uploaded file
        # content and user-supplied signal metadata are both untrusted,
        # tag-delimited inputs to this model (see
        # `build_execution_context_block` and the S3 reader tool), so
        # the guardrail's prompt-attack filter is the primary defense
        # against injected instructions in that content.
        chat_bedrock_kwargs["guardrails"] = {
            "guardrailIdentifier": guardrail_id,
            "guardrailVersion": guardrail_version,
            "trace": "enabled",
        }
    elif env.get(ALLOW_UNGUARDED_ENV_VAR) == ALLOW_UNGUARDED_ENV_VALUE:
        logger.warning(
            "No Bedrock Guardrail configured (aws.bedrock.guardrail_id/"
            "guardrail_version missing) - model invocations are NOT "
            "protected by a prompt-attack filter. Continuing only "
            "because %s=%s is set. Do not use this outside local "
            "development.",
            ALLOW_UNGUARDED_ENV_VAR,
            ALLOW_UNGUARDED_ENV_VALUE,
        )
    else:
        raise GuardrailNotConfiguredError(
            "aws.bedrock.guardrail_id/guardrail_version are not set in "
            "config.yaml, so model invocations would run without a "
            "prompt-attack filter. Copy the AgentGuardrailId/"
            "AgentGuardrailVersion outputs from the backend stack into "
            f"config.yaml, or set {ALLOW_UNGUARDED_ENV_VAR}="
            f"{ALLOW_UNGUARDED_ENV_VALUE} to explicitly run unguarded "
            "for local development only."
        )

    return chat_bedrock_kwargs


class Agent:
    """Agent wrapper with per-session state and trace capture."""

    def __init__(self, config_path: str | Path | None = None):
        self.config = load_config(config_path)

        bedrock_cfg = self.config["aws"]["bedrock"]
        chat_bedrock_kwargs = resolve_chat_bedrock_kwargs(bedrock_cfg)
        self.bedrock_model = ChatBedrock(**chat_bedrock_kwargs)

        self.tools, self.tool_factory = create_tools_from_config(self.config)
        self.system_prompt = self.config["prompts"]["system_template"]

        self.agent_graph = create_agent(
            model=self.bedrock_model,
            tools=self.tools,
            system_prompt=self.system_prompt,
        )

        execution_cfg = self.config.get("execution", {}) or {}
        loop_cfg = execution_cfg.get("loop_detector", {}) or {}
        self.loop_max_identical_actions = int(loop_cfg.get("max_identical_actions", 3))
        self.loop_window_size = int(loop_cfg.get("window_size", 10))

        circuit_breaker_cfg = execution_cfg.get("circuit_breaker", {}) or {}
        self.circuit_breaker_max_calls = int(circuit_breaker_cfg.get("max_calls", 2))
        self.circuit_breaker_cooldown_seconds = int(circuit_breaker_cfg.get("cooldown_seconds", 1))

        session_cache_cfg = execution_cfg.get("session_cache", {}) or {}
        max_cached_sessions = int(session_cache_cfg.get("max_sessions", 200))
        session_ttl_seconds = int(session_cache_cfg.get("ttl_seconds", 3600))

        # Bounded per-session caches. Eviction on access keeps memory
        # predictable in long-running AgentCore containers.
        self.session_conversations: TTLCache = TTLCache(
            maxsize=max_cached_sessions, ttl=session_ttl_seconds
        )
        self.session_states: TTLCache = TTLCache(
            maxsize=max_cached_sessions, ttl=session_ttl_seconds
        )
        self.session_loop_detectors: TTLCache = TTLCache(
            maxsize=max_cached_sessions, ttl=session_ttl_seconds
        )
        # Circuit breaker: caps identical back-to-back queries within a
        # session, per the `execution.circuit_breaker` settings above.
        self.session_circuit_breakers: TTLCache = TTLCache(
            maxsize=max_cached_sessions, ttl=session_ttl_seconds
        )

        logger.info(
            "Agent initialized",
            extra={
                "model_id": self.config["aws"]["bedrock"]["model_id"],
                "tool_count": len(self.tools),
                "max_cached_sessions": max_cached_sessions,
                "session_ttl_seconds": session_ttl_seconds,
            },
        )

    # ------------------------------------------------------------------
    # Session bootstrap
    # ------------------------------------------------------------------

    def _ensure_session(self, session_id: str) -> None:
        if session_id not in self.session_conversations:
            self.session_conversations[session_id] = []
            self.session_states[session_id] = ExecutionState()
            self.session_loop_detectors[session_id] = LoopDetector(
                max_identical_actions=self.loop_max_identical_actions,
                window_size=self.loop_window_size,
            )
            self.session_circuit_breakers[session_id] = CircuitBreaker(
                max_calls=self.circuit_breaker_max_calls,
                cooldown_seconds=self.circuit_breaker_cooldown_seconds,
            )

    # ------------------------------------------------------------------
    # Input/context construction
    # ------------------------------------------------------------------

    def _build_messages_for_invocation(
        self,
        session_id: str,
        user_message: str,
        task_metadata: Optional[Dict[str, Any]],
    ) -> List[BaseMessage]:
        """Build the messages list passed to the LangGraph agent."""
        messages: List[BaseMessage] = []

        conversation = self.session_conversations.get(session_id, [])
        for msg in conversation[-6:]:
            if msg["type"] == "human":
                messages.append(HumanMessage(content=msg["content"]))
            else:
                messages.append(AIMessage(content=msg["content"]))

        context_block = build_execution_context_block(
            self.session_states.get(session_id), task_metadata
        )
        if context_block:
            final_user_content = (
                f"{context_block}\n\n"
                "Use information from previous searches above. Do not repeat "
                "searches already performed unless different information is "
                "needed.\n\n"
                f"USER REQUEST: {user_message}"
            )
        else:
            final_user_content = user_message

        messages.append(HumanMessage(content=final_user_content))
        return messages

    # ------------------------------------------------------------------
    # Conversation helpers
    # ------------------------------------------------------------------

    def _record_tool_search_history(self, session_id: str, messages: List[BaseMessage]) -> None:
        execution_state = self.session_states.get(session_id)
        if not execution_state:
            return
        for msg in messages:
            if isinstance(msg, AIMessage):
                for call in getattr(msg, "tool_calls", None) or []:
                    args = call.get("args", {})
                    query_repr = (
                        args.get("query") or args.get("input") or args.get("question") or str(args)
                    )
                    execution_state.add_search_result(
                        f"{call.get('name', 'tool')}: {query_repr}",
                        {"tool": call.get("name"), "args": args},
                    )

    def _save_conversation(
        self,
        session_id: str,
        human_message: Optional[str] = None,
        ai_message: Optional[str] = None,
    ) -> None:
        if session_id not in self.session_conversations:
            return
        now = str(datetime.now())
        conversation = self.session_conversations[session_id]
        if human_message:
            conversation.append({"type": "human", "content": human_message, "timestamp": now})
        if ai_message:
            conversation.append({"type": "ai", "content": ai_message, "timestamp": now})

    # ------------------------------------------------------------------
    # Public entrypoint
    # ------------------------------------------------------------------

    def invoke(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Run one turn of the agent for the given payload."""
        user_message = payload.get("prompt", "Hello! How can I help you today?")
        session_id = payload.get("session_id", "default")
        job_id = payload.get("job_id")
        task_metadata = payload.get("metadata")
        human_response = payload.get("human_response")
        original_prompt = payload.get("original_prompt")

        self._ensure_session(session_id)
        execution_state = self.session_states[session_id]
        loop_detector = self.session_loop_detectors[session_id]
        circuit_breaker = self.session_circuit_breakers[session_id]

        # Bind the session's state into the ContextVar so tools called
        # during this invocation read the correct session's metrics even
        # if the container is handling multiple sessions concurrently.
        state_token = current_execution_state.set(execution_state)

        try:
            if human_response and original_prompt:
                formatted_input = format_continuation(
                    self.session_conversations.get(session_id, []),
                    human_response,
                    original_prompt,
                    execution_state,
                )
            else:
                formatted_input = user_message

            # Block identical queries fired back-to-back before doing any
            # other work. Distinct from the loop detector below: this
            # catches rapid re-submission of the *same* request (e.g. a
            # user or automated caller retrying), not a repeated action
            # the agent itself takes mid-reasoning.
            if not circuit_breaker.can_execute(formatted_input):
                execution_state.execution_metrics.record_error("circuit_breaker_blocked")
                return {
                    "status": "error",
                    "error": (
                        "This request was just submitted and is still on "
                        "cooldown. Please wait a moment before retrying."
                    ),
                    "session_id": session_id,
                    "job_id": job_id,
                    "circuit_breaker_blocked": True,
                    "execution_metrics": execution_state.execution_metrics.get_metrics(),
                }
            circuit_breaker.record_execution(formatted_input)

            # Check for loop before calling the model.
            if loop_detector.add_action("invoke", formatted_input):
                execution_state.execution_metrics.record_loop_detection()
                conversation = self.session_conversations.get(session_id, [])
                last_ai_response = next(
                    (msg["content"] for msg in reversed(conversation) if msg["type"] == "ai"),
                    None,
                )
                if last_ai_response:
                    logger.warning(
                        "Loop detected; returning previous response",
                        extra={"session_id": session_id},
                    )
                    return {
                        "status": "completed",
                        "result": last_ai_response,
                        "session_id": session_id,
                        "job_id": job_id,
                        "loop_detected": True,
                        "execution_metrics": execution_state.execution_metrics.get_metrics(),
                    }
                return {
                    "status": "error",
                    "error": (
                        "Loop detected. The agent was about to repeat the same "
                        "action. Please rephrase the request."
                    ),
                    "session_id": session_id,
                    "job_id": job_id,
                    "loop_detected": True,
                    "execution_metrics": execution_state.execution_metrics.get_metrics(),
                }

            start_time = datetime.now()
            messages_in = self._build_messages_for_invocation(
                session_id, formatted_input, task_metadata
            )

            # Each iteration maps to ~2 graph nodes (model + tool), so
            # double `max_iterations`.
            recursion_limit = max(4, int(self.config["agent"].get("max_iterations", 10)) * 2)
            result_state = self.agent_graph.invoke(
                {"messages": messages_in},
                config={"recursion_limit": recursion_limit},
            )
            end_time = datetime.now()

            all_messages: List[BaseMessage] = result_state.get("messages", [])
            self._record_tool_search_history(session_id, all_messages)
            invocation_result = InvocationResult(all_messages)
            execution_trace = invocation_result.execution_trace()

            human_question = invocation_result.human_input_request()
            if human_question is not None:
                execution_state.execution_metrics.record_human_interaction()
                self._save_conversation(
                    session_id,
                    human_message=user_message,
                    ai_message=human_question,
                )
                return {
                    "status": "interrupted",
                    "question": human_question,
                    "session_id": session_id,
                    "job_id": job_id,
                    "execution_metrics": execution_state.execution_metrics.get_metrics(),
                    "execution_trace": execution_trace,
                }

            final_output = invocation_result.final_output()
            execution_state.execution_metrics.execution_time = (
                end_time - start_time
            ).total_seconds()

            self._save_conversation(session_id, human_message=user_message, ai_message=final_output)

            return {
                "status": "completed",
                "result": final_output,
                "session_id": session_id,
                "job_id": job_id,
                "execution_metrics": execution_state.execution_metrics.get_metrics(),
                "execution_summary": execution_state.get_execution_summary(),
                "execution_trace": execution_trace,
            }

        except Exception as exc:  # pylint: disable=broad-except
            logger.error(
                "Agent execution failed",
                extra={"error_type": type(exc).__name__},
            )
            execution_state.execution_metrics.record_error(type(exc).__name__)
            return {
                "status": "error",
                "error": "An internal error occurred.",
                "session_id": session_id,
                "job_id": job_id,
                "execution_metrics": execution_state.execution_metrics.get_metrics(),
                "execution_trace": [],
            }
        finally:
            current_execution_state.reset(state_token)


app = BedrockAgentCoreApp()

agent: Optional[Agent] = None


@app.entrypoint
def invoke(payload):
    """Agent entrypoint."""
    global agent
    if agent is None:
        agent = Agent()
    return agent.invoke(payload)


if __name__ == "__main__":
    app.run()
