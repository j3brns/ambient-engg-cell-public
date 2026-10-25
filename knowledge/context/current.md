---
{
  "type": "Context",
  "title": "Working context during ambient ingestion",
  "description": "A dated handover, not a claim of completed runtime implementation.",
  "status": "draft",
  "generated": {
    "by": "codex/curator",
    "at": "2026-10-25T00:00:00+00:00"
  },
  "sources": [
    {
      "id": "session",
      "resource": "/sources/session-2026-10-24.md"
    },
    {
      "id": "provider",
      "resource": "https://github.com/j3brns/ambient-engg-cell-public/blob/main/docs/adr/0010-git-provider-cli.md"
    }
  ],
  "context_as_of": "2026-10-25T00:00:00+00:00"
}
---

# Current working context

The product is the baseline ambient application plus Kiro engineering. Preserve registry, sensors/signals, S3 triggers, schedules, jobs, standalone/job chat and human handovers. GitLab supplies Git/delivery; external work trackers are optional.[^session]

## Active milestone

Foundation PRs #1 and #3 are merged. The complete pinned ambient source is imported and local extraction is under verification. See the authoritative [implementation ledger](https://github.com/j3brns/ambient-engg-cell-public/blob/main/docs/IMPLEMENTATION_PLAN.md) for candidate results and blockers; this page is a handover, not a second task list. No AWS deployment or runtime acceptance is claimed.

PoC access: AWS profile/helper then MVP corporate IdP. Notifications: SES then Teams. Repository operations use native Git; gh bootstraps pre-PoC GitHub delivery and glab serves the GitLab PoC behind explicit adapters. Both application adapters remain planned.[^provider]

## Evidence and open gates

Structural knowledge checks establish schema, links and graph freshness, not truth or human approval. Pages remain draft. Code navigation uses direct search initially; Graphify and UBS have distinct purposes (navigation versus heuristic scanning).

Still unresolved: protected review/check enforcement, original-code licence, verified private security channel, installed GitLab access/runner mappings, live Kiro entitlement and AgentCore/network behaviour, numerical budgets and final Done convention. Continue local work; escalate the concrete missing capability at its gate.

See [overview](../project/overview.md), [requirements](../project/requirements.md), [evolution](../decisions/evolution.md) and [curation](../concepts/curation.md).

[^session]: Project session summary; explicit decisions distinguished from recommendations.
[^provider]: Delivery adapter decision.

## Development delegation

Contributor work uses a lightweight assignment contract and completion receipt with candidate-specific evidence; see [the convention](https://github.com/j3brns/ambient-engg-cell-public/blob/main/docs/WORK_PACKAGES.md). Concurrent writers require separate worktrees/clones and indexes. This is scaffold practice; application claims, fencing and durable receipts remain planned under K02.

Contributor policy and scaffold tooling govern development and ongoing maintenance after v1. Application runtime contracts have separate implementation and evidence obligations; neither concern substitutes for the other.

## Ingestion direction — 25 October 2026

The full upstream pin `7b9e0f1b7d45ac4c704e6f40090d029323e43c79` is imported at `eecd3a80f856a176d050ae7fef56ad3fe5111d6d`; a normal clone verifies authentic ancestry. Floci 2.3.0 native contracts and local extraction checks have run with mocks/emulation. The [ingestion plan](https://github.com/j3brns/ambient-engg-cell-public/blob/main/docs/AMBIENT_INGESTION_PLAN.md) defines the gates: G2/G3/G4 have local and fresh independent reproduction evidence; G5 acceptance requires final-head CI on PR #5, and G6 is outside the authorised no-AWS run. A reviewed stale-checkpoint replay defect is repaired, with independent re-review and mocked regressions. Kiro remains a separate later feature.
