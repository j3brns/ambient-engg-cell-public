---
{
  "type": "Architecture",
  "title": "Kiro engineering route",
  "description": "Concurrent bounded assignments extend the baseline ambient cell.",
  "status": "draft",
  "generated": {
    "by": "codex/curator",
    "at": "2026-10-24T22:03:01+00:00"
  },
  "sources": [
    {
      "id": "session",
      "resource": "/sources/session-2026-10-24.md"
    },
    {
      "id": "kiro",
      "resource": "https://kiro.dev/docs/cli/headless/"
    }
  ]
}
---

# Kiro engineering route

A ready card requests planning or planning plus execution. Kiro proposes decomposition; the platform validates the dependency graph and authority. Independent assignments execute concurrently in isolated sessions and branches. Integration joins child commits, runs protected checks and prepares a combined feature MR.[^session]

Step Functions owns external durable progression.[^session] Native Kiro workflows and subagents operate within bounded assignments; context isolation is not filesystem or credential isolation. Headless planning/continuation requires proof with a pinned Kiro version.[^kiro]

GitLab hosts target Git repositories, checks and MRs. Git handles clone/branch/commit/fetch/push; provider APIs supply review and CI semantics. It need not host the work queue. KiroCrew is an optional later interactive route, not the owner of factory progression.

See [baseline](baseline.md), [identity](identity.md), [requirements](../project/requirements.md) and [evidence](../concepts/evidence-learning.md).

[^session]: session
[^kiro]: kiro

Decision references: [orchestration ADR](https://github.com/j3brns/ambient-engg-cell-public/blob/foundation/scaffold-quality/docs/adr/0002-durable-progression.md), [isolation ADR](https://github.com/j3brns/ambient-engg-cell-public/blob/foundation/scaffold-quality/docs/adr/0003-concurrent-isolation.md).

See the [AWS reference blueprint](../blueprints/aws-coding-hosting.md) for supplied capabilities, adaptations and evidence limits.
