# 0002: Step Functions owns durable progression

Date: 24 October 2026 · Status: Accepted design; live integration pending

## Decision

In the context of **engineering jobs that outlive individual coding processes**, facing **human waits, retries and the risk of competing schedulers**, we decided to **use Step Functions Standard for durable progression, with job records and claims in the job service, SQS for buffering and Kiro workflows bounded to one assignment**, to achieve **make progression recoverable and give each transition one owner**, accepting **AWS coupling, orchestration cost and explicit adapter and reconciliation work**.

## Alternatives

A custom DynamoDB/SQS engine duplicates durable progression. Temporal adds an operated platform. Native Kiro workflows do not own external acceptance.

## Consequences and verification

Define authoritative transitions and reconcile uncertain starts and side effects. No competing dependency graph for externally tracked work.

**Verify:** Duplicate dispatch, stale completion, callback loss, cancellation and recovery rehearsals.

See [design](../DESIGN.md) and [brief](../BRIEF.md).
