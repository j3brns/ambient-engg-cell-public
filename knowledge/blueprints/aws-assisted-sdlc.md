---
{
  "type": "Reference Blueprint",
  "title": "AWS agent-assisted SDLC sample",
  "description": "AWS agent-assisted SDLC sample reference and adaptation map.",
  "status": "draft",
  "generated": {
    "by": "codex/curator",
    "at": "2026-10-24T22:05:38+00:00"
  },
  "sources": [
    {
      "id": "repo",
      "resource": "https://github.com/aws-samples/sample-agent-assisted-sdlc"
    }
  ],
  "review_scope": "Current README review; no pinned code audit or deployment"
}
---

# AWS agent-assisted SDLC sample

## Reference pattern

The sample connects a labelled GitHub issue to Step Functions and a hosted coding assistant. Shared and repository-specific plugins support exploration, implementation, critique and PR preparation. Gateway targets expose project-management and source-control operations through credential brokering.[^repo]

Its README labels the Kiro integration experimental and presents GitHub as the supplied tracker and source-control integration. This describes that sample’s integration, not every current Kiro capability.

## Adaptation and limits

Reuse relevant orchestration and adapter ideas in [engineering delivery](../architecture/engineering.md). Our cell retains the broader ambient application, supports target GitLab through a separate adapter and requires independent protected acceptance. Neither the issue label nor agent critique constitutes final authority.

Current README reviewed on 24 October 2026. This ingestion does not claim a pinned code audit, deployed security or demonstrated Kiro control parity. Revalidate the implementation and current Kiro interfaces before borrowing code.

[^repo]: repo
