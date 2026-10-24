# 0004: Protected GitLab checks govern change acceptance

Date: 24 October 2026 · Status: Accepted design; adapter pending

## Decision

In the context of **agent-produced changes destined for on-premises GitLab**, facing **correlated agent assumptions and checks that become stale after edits**, we decided to **require protected independent CI for the exact candidate revision and human review before protected merge, with publication through a constrained service**, to achieve **base acceptance on inspectable current evidence and bounded authority**, accepting **CI latency, review effort and repeated verification after relevant changes**.

## Alternatives

Agent review and local browser checks supply useful feedback but cannot replace independent acceptance. Automatic deployment is outside the scope.

## Consequences and verification

Repairs invalidate affected evidence. Lost publication acknowledgement requires reconciliation. Done means merged provisionally, subject to product confirmation.

**Verify:** Reject stale evidence; recheck revised candidates; reconcile successful push with lost acknowledgement; closed-unmerged MR is not Done.

See [design](../DESIGN.md) and [brief](../BRIEF.md).
