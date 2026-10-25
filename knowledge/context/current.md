---
{
  "type": "Context",
  "title": "Working context at initial wiki ingestion",
  "description": "A dated handover, not a claim of completed runtime implementation.",
  "status": "draft",
  "generated": {
    "by": "codex/curator",
    "at": "2026-10-24T22:29:13+00:00"
  },
  "sources": [
    {
      "id": "session",
      "resource": "/sources/session-2026-10-24.md"
    },
    {
      "id": "provider",
      "resource": "https://github.com/j3brns/ambient-engg-cell-public/blob/foundation/scaffold-quality/docs/adr/0010-git-provider-cli.md"
    }
  ],
  "context_as_of": "2026-10-24T22:29:13+00:00"
}
---

# Current working context

The product is the baseline ambient application plus Kiro engineering. Preserve registry, sensors/signals, S3 triggers, schedules, jobs, standalone/job chat and human handovers. GitLab supplies Git/delivery; external work trackers are optional.[^session]

## Active milestone

Foundation hardening precedes source import: locked tooling and package build, staged knowledge enforcement, ownership/security/contribution guidance and a real pinned UBS scan. See the authoritative [implementation ledger](https://github.com/j3brns/ambient-engg-cell-public/blob/foundation/scaffold-quality/docs/IMPLEMENTATION_PLAN.md); this page is a handover, not a second task list.

Implemented on the review branch: Python quality scaffold, Ruff complexity/logging checks, module-size gate, Make commands, both CI definitions, curated wiki and graph. The previous published head 8aca24a passed GitHub Quality. Foundation hardening and agent-guidance work passed 47 local tests and targeted fresh-agent decision trials; publication/current-head remote verification is the remaining F07 step. Initial runtime import/deployment has not happened.

PoC access: AWS profile/helper then MVP corporate IdP. Notifications: SES then Teams. Repository operations use native Git; gh bootstraps pre-PoC GitHub delivery and glab serves the GitLab PoC behind explicit adapters. Both application adapters remain planned.[^provider]

## Evidence and open gates

Structural knowledge checks establish schema, links and graph freshness, not truth or human approval. Pages remain draft. Code navigation uses direct search initially; Graphify and UBS have distinct purposes (navigation versus heuristic scanning).

Still unresolved: protected review/check enforcement, original-code licence, verified private security channel, installed GitLab access/runner mappings, live Kiro entitlement and AgentCore/network behaviour, numerical budgets and final Done convention. Continue local work; escalate the concrete missing capability at its gate.

See [overview](../project/overview.md), [requirements](../project/requirements.md), [evolution](../decisions/evolution.md) and [curation](../concepts/curation.md).

[^session]: Project session summary; explicit decisions distinguished from recommendations.
[^provider]: Delivery adapter decision.

## Development delegation

Contributor work uses a lightweight assignment contract and completion receipt with candidate-specific evidence; see [the convention](https://github.com/j3brns/ambient-engg-cell-public/blob/foundation/scaffold-quality/docs/WORK_PACKAGES.md). Concurrent writers require separate worktrees/clones and indexes. This is scaffold practice; application claims, fencing and durable receipts remain planned under K02.

Contributor policy and scaffold tooling govern development and ongoing maintenance after v1. Application runtime contracts have separate implementation and evidence obligations; neither concern substitutes for the other.

## Ingestion direction — 25 October 2026

Reproduce the pinned ambient baseline, use Floci for AWS integration contracts, and extract testable responsibilities before adding Kiro as a separate feature. The [ingestion plan](https://github.com/j3brns/ambient-engg-cell-public/blob/main/docs/AMBIENT_INGESTION_PLAN.md) defines AMB packages and G0–G6. All are queued. The latest instruction requires a clean branch for ingestion work, superseding the earlier direct-main route; live AWS reproduction is a separate G6 claim. No container runner or authentic local main checkout has yet been demonstrated.
