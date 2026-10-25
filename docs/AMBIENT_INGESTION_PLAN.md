# Ambient ingestion and refactoring plan

Status: G5 accepted in merged PR #5; phase R implementation merged in PR #6; strict rule-audit remediation active. Whole-repository sign-off remains withheld pending current closure evidence. Owner: integration coordinator. Updated: 25 October 2026.

## Outcome and scope

Reproduce the pinned AWS ambient application, extract independently testable responsibilities, and preserve its baseline capabilities. Floci supplies local AWS integration contract testing; Kiro is a later feature. This plan governs repository engineering work, not the application's assignment scheduler.

Source: https://github.com/aws-samples/sample-ambient-agent at `7b9e0f1b7d45ac4c704e6f40090d029323e43c79`. Recheck source integrity and licence before import. Imported source remains attributable; extraction and intentional behaviour changes are separate commits.

Retain agent registry, signal configuration, S3 intake, schedules, queued jobs, job views, standalone/job chat, conversations and human interruption/resumption. No capability may disappear merely to pass a gate. Do not introduce Kiro, Step Functions orchestration or delivery adapters during baseline extraction.

## Publication and coordination

The latest owner instruction places ingestion work on a clean branch from current main, superseding the earlier direct-main route for this work. Use `ingestion/ambient-reproduction-plan` for the plan, then isolated package branches and an integration branch. One integration writer publishes bounded, verified commits; writing agents use separate clones/worktrees, branches and indexes. Worker branches are staging areas; review the integrated candidate before publication. Do not bypass branch protection. G5 completes ingestion; subsequent features use the normal PR workflow. Live AWS reproduction remains a separate claim and can still be blocked.

A verified normal clone now has authentic ancestry at import commit `eecd3a80f856a176d050ae7fef56ad3fe5111d6d`; the earlier unborn-checkout blocker is resolved. Floci 2.3.0 native execution has local contract evidence. Container readiness is no longer a blanket local execution blocker; preserve the pin and document the actual runner used.

## Evidence contract for every package

Instantiate [WORK_PACKAGES.md](WORK_PACKAGES.md) with a named writer/reviewer, authentic base SHA, isolated workspace, dependency receipts, allowed paths and observable acceptance criteria before starting. Paths below are scope allocations; confirm exact file paths at assignment after inventory. The coordinator alone owns root configuration, lockfiles, CI, shared manifests, graph and integration branch.

A completion receipt contains:

```yaml
work_package: AMB-03
base_sha: actual-full-sha
candidate_sha: actual-full-sha
upstream_sha: 7b9e0f1b7d45ac4c704e6f40090d029323e43c79
outcome: passed  # passed, failed, blocked, needs_decision
criteria:
  - id: C1
    observed: actual-outcome
    evidence: retained-log-or-report-reference
checks:
  - command: actual-command
    exit_code: 0
    environment: tool-versions-and-image-digest
    evidence_sha256: actual-retained-artefact-digest
review: independent-review-reference
limitations: explicit-unverified-claims
```

This extends the existing receipt convention, not a new runtime service or implemented schema validator. Distinguish tested candidate SHA from GitHub's synthetic merge SHA if applicable. Hash artefacts and retain non-sensitive raw results in CI or a durable evidence store; links must be retrievable by the reviewer. Never commit secrets, real customer fixtures or raw sessions. A dry-run receipt cannot satisfy an execution criterion.

Preserve original package receipts. For each gate, add an integration receipt referencing those receipts and fresh checks for the exact combined candidate; do not rewrite historical package identities. An independent reviewer inspects the integration receipt. A green badge alone is insufficient. Required missing/skipped/failed/stale checks mean NO-GO; unavailable infrastructure means BLOCKED, not passed. Re-run affected checks and full integration acceptance after changes. Retain earlier evidence as historical.

## Go/no-go gates

| Gate | GO evidence | NO-GO / blocked action |
| --- | --- | --- |
| G0 — execution ready | AMB-00: authentic main checkout, source pin/licence verified, isolated worker/CI setup, evidence retention; source import prerequisites available; separately record container readiness | Preserve state; resolve access/protection/licence or runner gap. Inventory may continue; missing container runner blocks AMB-03 execution/G2, not G1 import; no invented execution evidence |
| G1 — intact import | AMB-01: complete upstream manifest matches imported files, notices retained, upstream history reachable, owning docs updated, import commit and source build/test outcomes recorded | Repair provenance/omissions first. Known upstream failures may be recorded here, but do not grant G2 or permit refactoring |
| G2 — baseline characterised | AMB-02/03/04: required unit/contract/scenario checks pass; complete retained-capability matrix; reproducible local build; each known defect has a failing reproducer and explicit disposition | Stop extraction on an affected path. A minimal owning bug fix may proceed separately with regression evidence; rerun baseline. No broad waiver or silent suppression |
| G3 — pilot extraction | AMB-05: one cohesive extraction preserves contracts and scenario outcomes; negative tests detect deliberate faults; packaging/entry points work | Revert/rework isolated candidate; adjust seam/test design before parallel expansion |
| G4 — extracted baseline | AMB-06/07: all retained capabilities pass local scenarios; integration owner combines changes serially; full build/checks/Floci suite pass; docs reflect implemented seams | Return affected package; do not cherry-pick a passing summary over failing combined behaviour |
| G5 — ingestion accepted | AMB-08: independent reproduction from clean checkout, all receipts/digests inspectable, current integration-candidate CI succeeds, no unresolved baseline-blocking defect or missing capability | Ingestion remains incomplete. Record precise blocker and next owner; continue only the authorised ingestion scope on its integration branch |
| G6 — AWS reproduction | AMB-09: disposable AWS deployment reproduces required baseline scenarios and cleans up; IAM/network/event wiring and runtime claims have live evidence | Mark live reproduction blocked/failed. Local completion is not relabelled end-to-end AWS reproduction |
| K-entry — Kiro feature | G5 and a separate Kiro feature contract; define which G6 live checks are prerequisites for its claims | No Kiro changes mixed into ingestion/refactoring. Missing Kiro entitlement/interface evidence blocks its live gate |

A gate pass permits the next dependent package, not automatic merge. Main publication requires the normal reviewed delivery step; record the resulting main SHA/CI after merge. G1 is source ingestion, G2 establishes local behaviour, and G5 completes the agreed ingestion/refactoring milestone. G6 can run alongside later local preparation after G5; deployment and cloud cost require the specific authorised account, budget and cleanup scope first.

## Agent work packages

| ID / owner role | Dependencies; allowed scope | Deliverable and passing evidence |
| --- | --- | --- |
| AMB-00 — integration/environment | None; checkout, runner setup, source/provenance inventory, docs | Confirm source SHA/licence, real main ancestry, clean disposable workspaces, available tooling, credential-free offline mode, retained artefact route and source-import prerequisites. Record Docker/OCI readiness separately: it is required for AMB-03 execution/G2, not AMB-01. Record every missing capability; G0 decision |
| AMB-01 — import writer | G0; `upstream/ambient/` and provenance document; coordinator handles root integration | History-preserving subtree import of the complete pinned source, including upstream tests/docs/infra/notices; path/hash/mode manifest comparison. No upstream edits. If history transfer is unavailable, stop and propose a provenance-preserving alternative before copying |
| AMB-02 — characterisation agent | G1; baseline tests/fixtures and capability inventory | Run existing backend/agent tests; distinguish live guardrail skips. Build/lint frontend and synthesize infrastructure with disposable config. Inventory every capability and actual entry point; record known failures with reproducers before fixes. Do not treat hand-written empty boto3 stubs as persistence evidence |
| AMB-03 — AWS adapter contract agent | G1; dedicated integration tests/fixtures; root dependencies via coordinator | Pin Floci image by release/digest; verify required operations against that pin. Add DynamoDB persistence/conditions, S3 object handling, SQS payload and partial-batch/error contracts; botocore Stubber for unsupported AgentCore boundary calls. Report API/behaviour gaps. Do not implement an emulator or silently substitute a success stub |
| AMB-04 — baseline scenario agent | AMB-02 inventory + AMB-03 harness; scenario tests and sanitised fixtures | Drive S3 event fixture → job → queue → worker → result; scheduled-event handler → job; registry CRUD; standalone/job chat; question → persisted answer → continuation. Include duplicate delivery, invalid input and failure recovery. Scripted agent responses replace model reasoning explicitly; event injection does not claim real AWS trigger wiring |
| AMB-05 — pilot extraction writer | G2; one inventory-selected cohesive component and tests | Extract validation/state decisions from effects at a demonstrated seam; preserve wire/storage contracts. Keep all callers coherent; cold-import, Lambda handler/package and differential scenario checks pass. A separate defect commit carries any intentional behaviour change. Independent reviewer approves G3 |
| AMB-06 — extraction writers | G3; disjoint inventory-confirmed components, one package instance per seam | Candidate seams: registry/signals; job persistence/dispatch; conversations/human continuation; execution adapter. Each gets an isolated workspace and fixed base, unit tests, preserved API/storage shape and unchanged scenario outcomes. Do not split an existing cohesive module just to create layers |
| AMB-07 — integration/UI/infra verifier | Accepted AMB-06 candidates; coordinator-owned shared outputs, UI/infra checks | Serial integration, regenerate locks/manifests/graph once; clean build, packaging and handler smoke checks, infrastructure synth/assertions, UI scenarios against controlled APIs and full local integration suite. Update docs/ADRs only where implementation or selected method changes; decide G4 |
| AMB-08 — independent reproducer | G4; read-only candidate review and disposable reproduction checkout | Re-run documented setup/build/unit/Floci/scenarios from clean checkout; compare manifests/receipts; audit no baseline loss, no production shims and no Kiro mixing. Obtain current integration-candidate CI result; decide G5 and close the ingestion milestone |
| AMB-09 — AWS verifier | G5 plus authorised disposable AWS environment; integration tests/deployment/cleanup records | Execute same portable contracts where applicable plus actual trigger wiring, permissions, AgentCore/session behaviour and recovery. Retain deployment IDs, versions, results, cost/cleanup evidence; decide G6. No live credentials available here is a blocker, not permission to simulate a pass |

AMB-02 and AMB-03 can proceed concurrently in isolated workspaces. AMB-04 follows their usable harness/inventory. AMB-06 parallelism begins only after the pilot validates seams; shared dependencies remain coordinator-owned. AMB-08 must not be the author of the candidate it accepts.

## Contract coverage and test strength

| Boundary | Minimum meaningful cases | Evidence limit |
| --- | --- | --- |
| Intake | Valid/invalid schema, irrelevant signal, encoded S3 key and object-version semantics where supported, repeated event | Direct handler invocation tests application logic, not AWS notification delivery |
| Persistence | Create/read/update/query, missing item, conditional conflict, persisted question/answer | Check only operations exercised; emulator timing/consistency is not AWS timing proof |
| Dispatch | Correct message, duplicate request with the existing idempotency layer enabled where implemented, partial-batch handling where present, retry after failure | Queue emulator does not prove Lambda event-source mapping behaviour |
| Agent boundary | Completed/interrupted/error/malformed output, invocation arguments/session ID, denial/throttle/timeout classification | Scripted model/Stubber proves client handling, not AgentCore or Kiro execution |
| Human continuation | Stop after question, saved context, valid answer, duplicate/late answer according to existing contract | Do not add target approval/fencing semantics silently during extraction |
| Presentation | Registry/jobs/chat/question states, API errors, continuation command and basic navigation | Controlled API fixtures do not prove identity or deployed APIs |
| Extraction | Before/after API outputs, DynamoDB writes and queued messages; documented intentional differences | Stable output alone cannot prove an unexercised side-effect path |

For unsupported behaviours, record the baseline limitation and decide whether it blocks a claim; do not retrofit target architecture under a refactor label. Defects that block a required G2 scenario need a focused correction before proceeding. Inventory determines supported contracts before tests prescribe them. Missing protection is a documented defect/claim limit, and introducing it is a separate intentional change. Test-strength evidence includes a malformed response and a deliberately broken duplicate/conditional-write invariant that the relevant tests demonstrably detect; a correctly handled duplicate may succeed, be rejected or repeat according to the documented baseline contract. Record the injected mutation and test failure; do not claim confidence from test count or coverage percentage alone.

## Failure, recovery and stop conditions

- Automation may inspect, implement within assigned scope, run local checks and repair its own failures. Escalate changed product semantics, unsafe dependencies, unsupported emulator operations or inaccessible environments. Continue independent unblocked work.
- Bound repair to two attempted fixes for the same unexplained failure, then return a blocked/needs-decision receipt with logs and hypotheses. Do not spend retries rewriting tests to accept unintended behaviour.
- Before each branch publication, record its remote SHA and reject a changed expected head. Refresh the integration base from genuine main changes. Reconcile genuine remote changes; never force-push. Preserve the previous accepted commit for rollback. Use a new revert commit for published defects, not rewritten history.
- A crash after push but before acknowledgement requires reading remote state before retrying. Reconcile CI and artefacts by candidate SHA.
- Keep untouched upstream files in the import commit. Phase R moves maintained modules into the selected application layout; avoid shadow copies, import interception and production compatibility shims. Update upstream manifests with explicit derived-file status so original provenance remains available.
- Run the same baseline scenarios before and after each extraction. Intentional fixes require separate expected-result changes and independent review. Keep failing known-defect reproducers distinct from the passing acceptance suite until fixed; G2 cannot pass with unresolved required scenarios.

## Current gate state

The full pinned upstream source is imported at remote `eecd3a80f856a176d050ae7fef56ad3fe5111d6d` via trusted workflow `40146876166`, with normal-clone verification. Local extraction and contract checks have progressed; [the implementation ledger](IMPLEMENTATION_PLAN.md#active-execution) records counts, baseline comparisons and limitations without duplicating package receipts here.

G2–G5 were accepted for the PR #5 ingestion candidate, now merged. Final head `83059e102ac0bc2a64407f1bc78e0d00d043c537` passed Quality `40149416374` and mocked reproduction `40149416424`; the ledger links the runs. These results do not accept the separate phase R candidate. G6 remains unexecuted and outside this run's authorised scope; mocked/emulated evidence does not establish AWS reproduction.

## Execution scope update

All tests in the authorised run are mocked/emulated. Do not execute G6 or contact live AWS; retain it as a separately blocked future claim. ADR 0012 selects a trusted branch-scoped runner for source import and a Git bundle for authentic local continuation. Local commit/tree identity has been matched to GitHub, superseding the unborn-checkout blocker; exact combined-candidate CI and independent reproduction remain required.

## Phase R — maintained application architecture

Refactor the accepted baseline into the [maintained layout](DESIGN.md#maintained-baseline-boundaries--phase-r). No Kiro, new scheduler, target delivery adapter or live AWS work is included. Preserve baseline behaviour and document intentional fixes separately. Original source remains in Git history with notices; do not retain a second runtime implementation merely for provenance.

| Package | Scope and dependency | Required closure evidence |
| --- | --- | --- |
| R0 — source/design reconciliation | Before structural edits; coordinator owns shared configuration | Three supplied sources reconciled with requirements; source identities and limits retained; fixed baseline candidate and capability matrix recorded |
| R1 — domain and platform | Isolated writer; depends on R0 | Pure decisions extracted; AWS/service collaborators injected into orchestration; no framework dependency in platform; positive/negative contract and handler checks preserve wire/storage shapes |
| R2 — baseline agent | Isolated writer; depends on R0 and agreed domain interface | Framework/tools/turn control move coherently; no platform-handler imports; interruption, continuation, replay and error checks preserve accepted baseline |
| R3 — delivery layout | Frontend, CDK and agent deployment assets; integrate R1/R2 serially | Root delivery surfaces use installed maintained package; clean frontend lint/build; offline CDK resource-identity comparison and packaging/entrypoint checks; no stale old-path assets |
| R4 — verification integration | Coordinator owns locks, CI, scanners and graph | Both CI adapters run actual maintained-source lint/format/size/tests; pinned UBS scans non-empty actual application sources with retained raw reports and independently dispositioned findings; baseline scenario/Floci contracts remain required |
| R5 — independent closure | Reviewer did not author candidate; fixed combined SHA | Clean-checkout reproduction; wheel/sdist build and installed import/handler/agent checks outside checkout; dependency-boundary checks; inspect receipts/scan reports and full baseline capability coverage; current combined-candidate CI succeeds |

Go/no-go is explicit: R0 authorises structural work only after its source and boundary review. R1/R2 may integrate only when their contract and negative checks pass. R3/R4 authorise closure review only after the combined candidate passes all required packaging, dependency, source-scanning and baseline checks. R5 accepts phase R only with fresh independent reproduction and exact-candidate CI; missing, skipped, stale or failing required checks leave phase R incomplete. A known scanner finding requires inspectable disposition, not a suppressed or fabricated clean result. New candidate changes invalidate affected evidence and require fresh combined acceptance.

Use the existing work-package receipts and evidence retention rules; no new runtime scheduler is introduced. Record environment, commands, candidate SHA and limitations. Preserve historical G5 evidence separately. G6 and Kiro remain outside phase R.

## Current resumption point — 25 October 2026

The source ingestion and maintained refactor are merged. Use the single [implementation ledger](IMPLEMENTATION_PLAN.md) for present work state, audit remediation, verification and remaining gates. This document retains package contracts and go/no-go definitions; it does not repeat a second mutable progress list. Maintenance retired the calculator in favour of bounded text inspection, retained receipt fixes and consolidated the runbook/knowledge. Current runtime safety work and its evidence belong to the ledger. Kiro, live AWS and target GitLab validation remain separately gated.
