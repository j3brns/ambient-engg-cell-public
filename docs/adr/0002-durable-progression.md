# 0002: Step Functions owns durable progression

Date: 24 October 2026

Status: Accepted design; live integration pending

## Context and purpose

Jobs must survive coding processes, human waits and retries. Competing schedulers could repeat work or external effects.

## Decision

Use Step Functions Standard for durable stages. The job service owns records, claims and decisions; SQS buffers dispatch. Kiro native workflows operate inside a bounded assignment.

## Alternatives considered

A custom DynamoDB/SQS engine duplicates durable progression. Temporal adds an operated platform. Native Kiro workflows do not own external acceptance.

## Consequences

Define authoritative transitions and reconcile uncertain starts and side effects. No competing dependency graph for externally tracked work.

## Verification

Duplicate dispatch, stale completion, callback loss, cancellation and recovery rehearsals.

See [technical design](../DESIGN.md) and [agreed brief](../BRIEF.md).
