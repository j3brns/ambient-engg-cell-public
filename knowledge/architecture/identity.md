---
{
  "type": "Architecture",
  "title": "Team access and workload authority",
  "description": "Separate initiating people, workloads and delegated authority.",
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

# Team access and workload authority

PoC human access uses the existing AWS credential profile through a local helper. MVP moves to corporate IdP browser sign-in. Separate workload IAM roles govern dispatch, execution and publication. The final federation mechanism remains open.[^session]

Corporate, team and repository configuration specialises guidance within mandatory constraints. Instructions are not enforcement. Credentials, approved consequences and independent acceptance remain outside agent-editable files.

Questions provide information; approvals bind to a versioned proposal and entitled reviewer. Notifications do not become approval records.

See [requirements](../project/requirements.md), [engineering](engineering.md) and [curation](../concepts/curation.md).

[^session]: session
