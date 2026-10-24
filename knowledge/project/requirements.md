---
{
  "type": "Requirements",
  "title": "Requirements and authority",
  "description": "Agreed behaviour, recommendations and remaining decisions.",
  "status": "draft",
  "generated": {
    "by": "codex/curator",
    "at": "2026-10-24T22:03:01+00:00"
  },
  "sources": [
    {
      "id": "session",
      "resource": "/sources/session-2026-10-24.md"
    }
  ]
}
---

# Requirements and authority

Human choices: conditional readiness; automatic continuation after plan approval; concurrent assignments in one repository; one repository per executable card; related children integrated into one feature MR per repository; bounded repair; relevant browser tests; team scope; layered guidance; PoC helper/SES and MVP IdP/Teams.[^session]

Selected architecture recommendations: separate AgentCore sessions/clones, Step Functions durable progression and constrained publication. These are recorded in ADRs and require verification; they are not claims of deployed capability.

Done-as-merged remains provisional. Exact identity mappings, Kiro entitlement, live API compatibility, network routes and numerical limits are unresolved.

See [engineering](../architecture/engineering.md), [identity](../architecture/identity.md), [history](../decisions/evolution.md) and [current context](../context/current.md).

[^session]: session

Canonical [ADR index](https://github.com/j3brns/ambient-engg-cell-public/blob/foundation/scaffold-quality/docs/adr/README.md).
