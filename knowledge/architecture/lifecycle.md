---
{
  "type": "Architecture",
  "title": "Human handover and recovery",
  "description": "Human handover and recovery.",
  "status": "draft",
  "generated": {
    "by": "codex/curator",
    "at": "2026-10-24T22:04:47+00:00"
  },
  "sources": [
    {
      "id": "rc",
      "resource": "/sources/rc31.md"
    }
  ]
}
---

# Human handover and recovery

The blueprint distinguishes information requests from approvals. Persist the request and expected version before waiting. An answer supplies missing information; approval binds authority to an immutable proposal, reviewer entitlement and expiry.[^rc]

A human reply may continue through a fresh worker; recheck permissions and active attempt. Runtime session continuity does not establish Kiro-native continuity. Lost callbacks, early responses and late completions need durable reconciliation. Stopping progression does not automatically terminate remote compute.

Cancellation denies new effects. An action already in flight with an unknown result remains reconciling until its destination is checked. Retry delivery separately from retrying a business action. Shared budgets cover children and repeated repairs, not just one invocation.

Current engineering flow: plan → validated child graph → concurrent independent implementations → serial integration → protected exact-revision checks → MR review. Baseline document and scheduled-service jobs may use different execution routes and have no repository. Production deployment remains outside the engineering cell.

See [baseline](baseline.md), [contracts](contracts.md), [engineering](engineering.md) and [current context](../context/current.md).

[^rc]: rc
