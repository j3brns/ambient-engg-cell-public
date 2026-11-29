---
{
  "type": "Context",
  "title": "Current Ambient Engineering Cell working context",
  "description": "Dated working context for Jobs clarification safety and Kiro feasibility.",
  "status": "draft",
  "generated": {
    "by": "codex/curator",
    "at": "2026-11-29T00:44:47+00:00"
  },
  "sources": [
    {
      "id": "session",
      "resource": "/sources/session-2026-10-24.md"
    },
    {
      "id": "provider",
      "resource": "https://github.com/j3brns/ambient-engg-cell-public/blob/main/docs/adr/0010-git-provider-cli.md"
    },
    {
      "id": "calculator-policy",
      "resource": "https://github.com/j3brns/ambient-engg-cell-public/blob/main/docs/adr/0015-maintained-application.md"
    },
    {
      "id": "ledger",
      "resource": "https://github.com/j3brns/ambient-engg-cell-public/blob/main/docs/IMPLEMENTATION_PLAN.md"
    },
    {
      "id": "tk-pilot",
      "resource": "https://github.com/j3brns/ambient-engg-cell-public/pull/56"
    }
  ],
  "context_as_of": "2026-11-29T00:44:47+00:00"
}
---

# Current working context

The product is the baseline ambient application plus Kiro engineering. Preserve registry, sensors/signals, S3 triggers, schedules, jobs, standalone/job chat and human handovers. GitLab supplies Git/delivery; external work trackers are optional.[^session]

## Active milestone

The task provenance pilot uses coordinator-assigned `tk` tickets for task history and evidence. The [contributor workflow](https://github.com/j3brns/ambient-engg-cell-public/blob/main/CONTRIBUTING.md#task-provenance-pilot) explains the assignment, review and closure steps. The ledger still owns milestones and release gates.[^ledger] The pilot work item and its evidence are linked from the pilot PR.[^tk-pilot]

Jobs clarification work now covers revision checks, draft recovery, and separate sender and worker delivery evidence. The A2UI spike exercises one scripted clarification surface through Jobs persistence in Floci and a mocked API in the browser. A second offline harness reuses the surface reader for plan review with simulated reviewer and revision checks. The latest worker fence on GitHub `main` is dormant because the producer emits no marker. Follow the [implementation ledger](https://github.com/j3brns/ambient-engg-cell-public/blob/main/docs/IMPLEMENTATION_PLAN.md) for candidate checks, rollout gates and the remaining Kiro evidence. These changes have no current live AWS or hosted Kiro acceptance.[^ledger]

## Historical foundation context — 25 October 2026

Foundation PRs #1 and #3 are merged. PR #5 merged the complete pinned ambient source and accepted local ingestion baseline. PR #6 merged the maintained package refactor at `6428483b759ee1e9b3cd0e5134bc0e6d7e30f6ea`, and PR #7 merged the opening-diagram wrap at `70a21a19e7cb65624b776743aa9e5981bfe019d0`. Those checks apply to their recorded candidates.

PoC access: AWS profile/helper then MVP corporate IdP. Notifications: SES then Teams. Repository operations use native Git; gh bootstraps pre-PoC GitHub delivery and glab serves the GitLab PoC behind explicit adapters. Both application adapters remain planned.[^provider]

## Historical evidence and open gates — 25 October 2026

Structural knowledge checks establish schema, links and graph freshness, not truth or human approval. Pages remain draft. Code navigation uses direct search initially; Graphify and UBS have distinct purposes (navigation versus heuristic scanning).

Still unresolved: protected review/check enforcement, original-code licence, verified private security channel, installed GitLab access/runner mappings, live Kiro entitlement and AgentCore/network behaviour, final Done convention and production recovery acceptance. Continue local work; escalate the concrete missing capability at its gate.

See [overview](../project/overview.md), [requirements](../project/requirements.md), [evolution](../decisions/evolution.md) and [curation](../concepts/curation.md).

[^session]: Project session summary; explicit decisions distinguished from recommendations.
[^provider]: Delivery adapter decision.
The offline plan-decision spike proves exact-revision persistence and leaves production identity and dispatch as open milestones in the ledger.[^ledger]

[^ledger]: The implementation ledger owns current progress, candidate evidence and outstanding activation gates.

The offline plan decision stores an exact-revision dispatch intent with approval. The offline consumer ties pending work and its receipt to that intent. The implementation ledger tracks the remaining execution handoff and live acceptance gates.[^ledger]

Offline work materialization verifies artifact bytes against the approved plan digest and checks a bounded JSON steps schema. The execution route must independently verify the bytes it uses.[^ledger]

## Development delegation

Contributor work uses a lightweight assignment contract and completion receipt with candidate-specific evidence; see [the convention](https://github.com/j3brns/ambient-engg-cell-public/blob/main/docs/WORK_PACKAGES.md). Concurrent writers require separate worktrees/clones and indexes. This is scaffold practice; application claims, fencing and durable receipts remain planned under K02.

Contributor policy and scaffold tooling govern development and ongoing maintenance after v1. Application runtime contracts have separate implementation and evidence obligations; neither concern substitutes for the other.

Jobs clarification and direct human appends leave room for a reply. On a capacity rejection, the Jobs interface keeps the draft for session recovery and can download the complete loaded history. Follow the implementation ledger and runbook.[^ledger]

## Ingestion direction — 25 October 2026

The full upstream pin `7b9e0f1b7d45ac4c704e6f40090d029323e43c79` is imported with authentic ancestry. G5 was accepted for merged PR #5: final head `83059e102ac0bc2a64407f1bc78e0d00d043c537` passed Quality `40149416374` and mocked reproduction `40149416424`. Phase R now maintains src/ambient_cell domain/platform/agent packages, root frontend/infrastructure and a single Python lock. Its implementation merged in PR #6. Its gates include installed-package and dependency checks, actual-source UBS with independent disposition, baseline-preservation CI and fresh reproduction. The [plan](https://github.com/j3brns/ambient-engg-cell-public/blob/main/docs/AMBIENT_INGESTION_PLAN.md) owns closure; historical maintained-refactor receipts retain their candidate identities, while the ledger tracks current audit remediation separately from historical G5. G6 remains unexecuted and outside the no-AWS run. Kiro remains later.

## Source reconciliation

All three supplied attachments were read in full and reconciled in [the coverage matrix](https://github.com/j3brns/ambient-engg-cell-public/blob/main/docs/reviews/maintained-source-reconciliation.md). Symphonic informs contributor isolation, inspectable evidence and learning; its orchestration runtime is not adopted. The ambient article supplies the baseline contract. Coding-agent hosting claims guide later feasibility and do not prove current APIs, attachment behaviour or Kiro authentication. Curated source pages remain draft rather than live-verified capability records.


## Maintained application evidence — 25 October 2026

Phase R is implemented and merged through [PR #6](https://github.com/j3brns/ambient-engg-cell-public/pull/6). The [historical maintained review](https://github.com/j3brns/ambient-engg-cell-public/blob/main/docs/reviews/maintained-refactor.md) binds independent reproduction to source tree d888f39d and passing Quality/runtime/image runs. These results are not current-main certification; current audit findings and exact-candidate checks still govern sign-off. The installed package separates pure policy, explicit job-effect ports/AWS composition and the baseline framework agent. Frontend/CDK assets are maintained at root; history and MIT-0 notices preserve the source. The frozen refactor UBS evidence covered 70 actual Python files with independently reviewed findings. The later main audit scanned 71 files; its expanded scope requires current reconciliation, not an asserted clean result. Kiro and live AWS remain separate.


## Completed source curation

**KQ01 — draft ingestion complete:** the AWS Lambda MicroVM sandbox article and supplied Lambda evolution commentary share one maintained source record and synthesis. The [comparison](../blueprints/aws-lambda-execution-options.md) records primary-source checks, corrections and limitations. MicroVM lifespan, Managed Instances invocation timeouts and isolation differ from the broader pasted claims; tenant execution isolation does not replace resource authorisation. No code sample audit, live compatibility, cost measurement or architecture adoption is claimed. A future hosting change still needs a separate evidenced ADR.

## Current tool replacement

The owner retired the calculator and its evaluation dependency. The maintained example is bounded text metadata (`text_inspection`/`inspect_text`), with configuration, factory and import callers migrated. Earlier calculator hardening results remain historical; new installed tests and a fresh scan govern replacement acceptance. The decision is recorded in the maintained-application ADR. The receipt verifier’s contextual input validation remains implemented.[^calculator-policy]

[^calculator-policy]: Maintained application ownership and explicit example-tool replacement.


## Historical runtime safety maintenance

The owner requested remediation after targeted review reproduced coerced automatic-execution flags, partial notification provisioning and hidden storage failures. The maintained design/runbook now specify strict signal input, inactive pending provisioning, a per-message pre-invocation marker, bounded conversations/log previews and explicit retention/deletion/monitoring configuration. Follow the [ledger](https://github.com/j3brns/ambient-engg-cell-public/blob/main/docs/IMPLEMENTATION_PLAN.md) for candidate evidence. No live application deployment or production sign-off is implied; standalone-chat fencing, paginated storage and live recovery remain separate gaps.[^session]

Deployment smoke preparation now includes a shared read-only harness with GitHub/GitLab entry points; live execution and provider trust are unverified. See docs/IMPLEMENTATION_PLAN.md for status.

Sandbox first-deployment and teardown workflow preparation is in progress through one shared delivery script and GitHub/GitLab adapters. Model/runtime denies are explicit for rehearsal. Live IAM/bootstrap commissioning remains blocked; see docs/IMPLEMENTATION_PLAN.md.

Delivery target account and role identities are injected provider configuration rather than workflow literals.

Preparation findings are being remediated in maintained frontend/CDK owners. Known dependency audit findings are patched; live bootstrap/CloudFormation permissions remain unverified. Follow docs/IMPLEMENTATION_PLAN.md, not historical assembly approvals.

AWS sample-ambient-agent main was rechecked at the existing import pin; no new source ingestion is needed. Offline bootstrap review preparation now uses pinned CDK output and official AWS handler schemas. IAM execution policy and application boundary remain unapproved; see docs/IMPLEMENTATION_PLAN.md.

B01 implements scoped bootstrap execution policies and immutable application boundaries with role namespace isolation and shared review artifacts. A generated operator-run read-only validator is the next AWS gate; no bootstrap, IAM mutation or deployment is performed. See docs/IMPLEMENTATION_PLAN.md for current evidence.

[^tk-pilot]: Task provenance pilot and review evidence.
