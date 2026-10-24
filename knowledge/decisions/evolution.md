---
{
  "type": "Decision history",
  "title": "Scope evolution and superseded statements",
  "description": "Preserve corrections rather than presenting earlier suggestions as agreement.",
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

# Scope evolution and superseded statements

The current session contains successive clarifications, not a single static specification.[^session]

| Earlier statement | Current treatment | Reason |
| --- | --- | --- |
| Coding queue is the whole application | Superseded | User restored the baseline ambient application and sensors |
| Baseline S3/schedules/general chat may be disabled as extras | Superseded | Baseline remains available unless a concrete incompatibility is shown |
| Worktrees are a user preference | Corrected | User described one method and asked for the best selection |
| One implementation per repository | Rejected | Same-repository concurrency is required |
| SQS/DynamoDB alone owns durable progression | Superseded recommendation | Step Functions retained as selected design |
| GitLab must be the work tracker | Corrected | GitLab provides Git/delivery; queue source is interchangeable |
| Crew is needed for terminal collaboration | Corrected | Native shell attachment is a lower-priority route; Crew may be added later |

[ADR 0007](https://github.com/j3brns/ambient-engg-cell-public/blob/foundation/scaffold-quality/docs/adr/0007-baseline-ambient.md) records restoration of baseline scope and supersedes the selective scope of ADR 0001. ADRs remain the canonical decision records in the project documentation, with supersession made explicit there. This page is a sourced account of evolution, not authority to silently rewrite accepted decisions.

See [baseline](../architecture/baseline.md), [requirements](../project/requirements.md) and [current context](../context/current.md).

[^session]: session
