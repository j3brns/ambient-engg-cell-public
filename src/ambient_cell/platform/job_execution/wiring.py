# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""AWS composition root for the worker's used effect ports."""

from datetime import datetime

from ambient_cell.platform.job_execution import (
    agent_client,
    checkpoint_store,
    conversation_store,
    status,
)
from ambient_cell.platform.job_execution.clients import agent_table, task_table
from ambient_cell.platform.job_execution.effects import JobEffects
from ambient_cell.platform.job_execution.worker import JobWorker


class DynamoJobs:
    def load(self, job_id):
        return task_table.get_item(Key={"jobId": job_id}, ConsistentRead=True).get("Item")

    def load_agent(self, agent_id):
        return agent_table.get_item(Key={"agentId": agent_id}).get("Item")

    def observe_handover(self, job_id, admission_id, message_id):
        status.observe_handover_delivery(job_id, admission_id, message_id)

    def bind_handover(self, job_id, admission_id, message_id):
        return status.bind_handover_execution(job_id, admission_id, message_id)

    def claim(self, job, message_id, *, admission_id=None):
        return status.claim_execution(job, message_id, admission_id=admission_id)

    def publish(
        self, job_id, message_id, state, text, *, admission_id=None, clarification_surface=None
    ):
        return status.publish_execution(
            job_id,
            message_id,
            state,
            text,
            admission_id=admission_id,
            clarification_surface=clarification_surface,
        )

    def append_log(self, job_id, level, message):
        status.append_execution_log(job_id, level, message)


class DynamoConversations:
    def context(self, session_id, agent_id):
        return conversation_store.load_conversation_context(session_id, agent_id)

    def save_turn(
        self, session_id, agent_id, human, text, *, user_id, turn_id, job_id, admission_id=None
    ):
        conversation_store.save_conversation_turn(
            session_id,
            agent_id,
            human,
            text,
            user_id=user_id,
            turn_id=turn_id,
            job_id=job_id,
            admission_id=admission_id,
        )


class DynamoCheckpoints:
    def begin(self, message_id, identity):
        return checkpoint_store.begin(message_id, identity)

    def load(self, message_id):
        return checkpoint_store.load(message_id)

    def save(self, message_id, result):
        checkpoint_store.save(message_id, result)


class AgentCoreRuntime:
    def __init__(self, client_factory=agent_client.agentcore_client_for_arn):
        self.client_factory = client_factory

    def invoke(self, *, agent_arn, session_id, prompt, job_id):
        response = agent_client.invoke_agent(
            agent_arn,
            session_id,
            prompt,
            job_id,
            client_factory=self.client_factory,
        )
        return agent_client.read_agent_response(response, include_surface=True)


def build_worker(*, runtime=None) -> JobWorker:
    return JobWorker(
        JobEffects(
            jobs=DynamoJobs(),
            conversations=DynamoConversations(),
            checkpoints=DynamoCheckpoints(),
            runtime=runtime if runtime is not None else AgentCoreRuntime(),
            now=datetime.utcnow,
        )
    )
