# 0003: Separate AgentCore sessions and independent clones

Date: 24 October 2026

Status: Accepted design; concurrency spike pending

## Context and purpose

Assignments must execute concurrently against one repository without sharing process, port or credential state.

## Decision

Give each executable assignment its own AgentCore session, independent clone and branch at a recorded base SHA. Serialise writes to a dedicated integration branch and verify the combined revision.

## Alternatives considered

Git worktrees are a useful host-local method, but do not provide process isolation and share administrative files. Kiro subagents isolate context rather than the environment.

## Consequences

More clone and dependency setup costs; cache optimisation follows measurement. Dependent assignments consume an explicit integrated revision.

## Verification

Two same-repository assignments concurrently; process loss/recovery; conflicting integration and stale publisher tests.

See [technical design](../DESIGN.md) and [agreed brief](../BRIEF.md).
