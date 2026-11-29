# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""The worker's explicit effect boundary, independent of boto3 construction.

Only operations used by orchestration belong here. AWS adapters implement these
ports in wiring.py; tests supply doubles directly without changing globals.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Protocol


class Jobs(Protocol):
    def load(self, job_id: str) -> dict | None: ...
    def load_agent(self, agent_id: str) -> dict | None: ...
    def observe_handover(self, job_id: str, admission_id: str, message_id: str) -> None: ...
    def bind_handover(self, job_id: str, admission_id: str, message_id: str) -> bool: ...
    def claim(self, job: dict, message_id: str, *, admission_id: str | None = None) -> bool: ...
    def publish(
        self,
        job_id: str,
        message_id: str,
        status: str,
        text: str,
        *,
        admission_id: str | None = None,
        clarification_surface: str | None = None,
    ) -> bool: ...
    def append_log(self, job_id: str, level: str, message: str) -> None: ...


class Conversations(Protocol):
    def context(self, session_id: str, agent_id: str) -> str: ...
    def save_turn(
        self,
        session_id: str,
        agent_id: str,
        human: str,
        text: str,
        *,
        user_id: str | None,
        turn_id: str,
        job_id: str,
        admission_id: str | None = None,
    ) -> None: ...


class Checkpoints(Protocol):
    def begin(self, message_id: str, identity: str) -> bool: ...
    def load(self, message_id: str) -> dict | None: ...
    def save(self, message_id: str, result: dict) -> None: ...


class Runtime(Protocol):
    def invoke(
        self, *, agent_arn: str, session_id: str, prompt: str, job_id: str
    ) -> tuple[str, str, bool] | tuple[str, str, bool, str]: ...


@dataclass(frozen=True)
class JobEffects:
    jobs: Jobs
    conversations: Conversations
    checkpoints: Checkpoints
    runtime: Runtime
    now: Callable[[], datetime]
