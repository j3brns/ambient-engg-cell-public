---
{
  "type": "Architecture",
  "title": "Job and execution contracts",
  "description": "Job and execution contracts.",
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

# Job and execution contracts

The blueprint separates signal, job, assignment, attempt/session, proposal/approval, evidence and external action receipt. A logical job outlives a worker. A session provides reasoning continuity and must not be confused with the job or the current authorised attempt.[^rc]

Validate schema, resolved scope, active attempt and evidence before conditional progression. Large artefacts are stored by reference and digest. Dispatch and callbacks are idempotent; uncertain external effects require reconciliation. A callback token belongs to a trusted service, not a model prompt or shell environment.

Application outcomes are completed, interrupted or error. An adapter validates the native harness response; asking a model to return JSON is not conformance. Completed means a stage returned, not that the change is accepted.

Publication is a distinct consequence. Check target, canonical arguments, candidate digest, active generation and current authority. Gateway controls are insufficient if direct shell/API access can perform the same mutation. The coding environment does not hold the publisher's credentials.

See [lifecycle](lifecycle.md), [identity](identity.md), [engineering](engineering.md) and [evidence](../concepts/evidence-learning.md).

[^rc]: rc
