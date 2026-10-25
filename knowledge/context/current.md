---
{
  "type": "Context",
  "title": "Working context during maintained architecture refactor",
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

Foundation PRs #1 and #3 are merged. PR #5 merged the complete pinned ambient source and accepted local ingestion baseline. Phase R now refactors maintained package boundaries. See the authoritative [implementation ledger](https://github.com/j3brns/ambient-engg-cell-public/blob/main/docs/IMPLEMENTATION_PLAN.md) for candidate results and blockers; this page is a handover, not a second task list. No AWS deployment or runtime acceptance is claimed.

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

The full upstream pin `7b9e0f1b7d45ac4c704e6f40090d029323e43c79` is imported with authentic ancestry. G5 was accepted for merged PR #5: final head `83059e102ac0bc2a64407f1bc78e0d00d043c537` passed Quality `40149416374` and mocked reproduction `40149416424`. Phase R now maintains src/ambient_cell domain/platform/agent packages, root frontend/infrastructure and a single Python lock. Its gates include installed-package and dependency checks, actual-source UBS with independent disposition, baseline-preservation CI and fresh reproduction. The [plan](https://github.com/j3brns/ambient-engg-cell-public/blob/main/docs/AMBIENT_INGESTION_PLAN.md) owns closure; the maintained-refactor receipt and current pull-request checks govern acceptance separately from historical G5. G6 remains unexecuted and outside the no-AWS run. Kiro remains later.

## Source reconciliation

All three supplied attachments were read in full and reconciled in [the coverage matrix](https://github.com/j3brns/ambient-engg-cell-public/blob/main/docs/reviews/maintained-source-reconciliation.md). Symphonic informs contributor isolation, inspectable evidence and learning; its orchestration runtime is not adopted. The ambient article supplies the baseline contract. Coding-agent hosting claims guide later feasibility and do not prove current APIs, attachment behaviour or Kiro authentication. Curated source pages remain draft rather than live-verified capability records.


## Maintained application evidence — 25 October 2026

Phase R is implemented and published for review in [PR #6](https://github.com/j3brns/ambient-engg-cell-public/pull/6). The [maintained review](https://github.com/j3brns/ambient-engg-cell-public/blob/refactor/maintained-application/docs/reviews/maintained-refactor.md) binds independent reproduction to source tree d888f39d and passing Quality/runtime/image runs; current-head checks still govern acceptance. The installed package separates pure policy, explicit job-effect ports/AWS composition and the baseline framework agent. Frontend/CDK assets are maintained at root; history and MIT-0 notices preserve the source. UBS scans70 actual Python files with independently reviewed findings, not an asserted clean result. Kiro and live AWS remain separate.


## Next curation queue

**KQ01 — queued, not ingested:** Julian requested on 25 October 2026 that [Running self-hosted AI agent sandboxes with AWS Lambda MicroVMs](https://aws.amazon.com/blogs/compute/running-self-hosted-ai-agent-sandboxes-with-aws-lambda-microvms/) be ingested at the next knowledge curation. The URL/title were checked; no source synthesis or architecture decision has been adopted yet.

At that curation, create the sourced record and compare its execution-sandbox/control-plane boundaries with the existing AgentCore hosting material. Review isolation, lifecycle/persistence, identity/credential scope, networking, concurrency, dispatch/deduplication and recovery claims. Verify current API/region/quota and exactly-once wording against primary documentation before promoting claims. Link the synthesis and regenerate the graph. Keep the present phase R implementation and accepted ADRs unchanged unless a separately evidenced decision supersedes them.
