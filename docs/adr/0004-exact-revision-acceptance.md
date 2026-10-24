# 0004: Protected GitLab checks govern change acceptance

Date: 24 October 2026

Status: Accepted design; adapter pending

## Context and purpose

Agent reports and generated tests can share mistaken assumptions. A passed check for an earlier commit cannot accept a later candidate.

## Decision

Publish through a constrained service; bind protected independent checks to the exact candidate SHA and acceptance profile. Human review and GitLab protected merge remain authoritative.

## Alternatives considered

Agent review and local browser checks supply useful feedback but cannot replace independent acceptance. Automatic deployment is outside the scope.

## Consequences

Repairs invalidate affected evidence. Lost publication acknowledgement requires reconciliation. Done means merged provisionally, subject to product confirmation.

## Verification

Reject stale evidence; recheck revised candidates; reconcile successful push with lost acknowledgement; closed-unmerged MR is not Done.

See [technical design](../DESIGN.md) and [agreed brief](../BRIEF.md).
