# Implementation plan and progress

Owner: project maintainer · Updated: 25 October 2026

This is the implementation ledger. ADRs own design decisions; the OKF corpus explains sourced context. Status means evidence is available, not merely a file exists. Initial scaffold PR #1 is merged. Foundation hardening PR #3 is merged. The latest owner instruction requires a clean branch for ingestion work; issue #2 tracks remaining gates.

| ID | Work | Status | Exit evidence / dependency |
| --- | --- | --- | --- |
| F01 | Baseline brief, ADRs, coding standards and both CI adapters | Merged | Foundation PRs #1/#3; subsequent candidate checks do not establish live runtime |
| F02 | Curated OKF, AWS blueprint ingestion and deterministic graph | Implemented draft | Profile/freshness tests; no human factual verification asserted |
| F03 | Staged knowledge validation | Implemented; tested | Regression proves unstaged graph cannot conceal stale staged content |
| F04 | Locked environment, build and CI toolchain | Implemented; tested locally | Locked sync, reproducible commands, offline package build and immutable references where verified |
| F05 | Ownership and contributor/security guidance | Files implemented; enforcement pending | CODEOWNERS and guides; branch protection/required-check and target GitLab membership verification outstanding |
| F06 | Pinned UBS execution and reporting | Implemented; scanned with findings | Real non-empty scan, validated inventory/totals, raw reports and independent disposition; no fake clean claim |
| F07 | Foundation verification and documentation reconciliation | Merged | PR #3; application verification is tracked separately |
| A01 | Pinned intact import | Imported; provenance verified | Complete upstream pin imported at eecd3a8 via trusted workflow 40146876166; normal clone verified |
| A02 | Reproduce, contract-test and extract baseline | G5 accepted; PR #5 merged | Final head 83059e1 passed Quality 40149416374 and mocked reproduction 40149416424; G6 unexecuted |
| R01 | Maintained application architecture | Implemented; candidate acceptance tracked on PR #6 | Phase R gates: installed packaging, dependency boundaries, actual-source UBS, preserved baseline CI and independent reproduction |
| A04 | Lambda MicroVM sandbox article curation | Queued for next knowledge curation | KQ01 in knowledge/context/current.md; compare with AgentCore hosting before proposing any ADR change |
| D01 | Portable graphical documentation site | Implemented; locally verified | Locked build, canonical publication selection, original Symphonic videos, playback/pause/reduced-motion and four viewport checks; see reviews/documentation-site.md. Provider deployment conditional |
| A03 | Code index evaluation | Queued after import | Pin Graphify, test representative navigation questions and Kiro access; compare accuracy against direct search |
| K01 | Hosted Kiro feasibility | Queued | Auth/entitlement, planning stop/continue, required tool startup, isolated concurrency and recovery proven live |
| K02 | Durable engineering execution | Queued | Claims, budgets, callback/cancellation fencing and integration, with independent tests |
| G01 | gh pre-PoC delivery adapter | Queued | Scoped live publication and exact-revision evidence contracts |
| G02 | glab GitLab PoC adapter | Queued | Network/DNS/CA, scoped credentials and MR/pipeline parity on installed instance |
| U01 | Team Kanban and plan/child workflow | Queued | Plan modes, questions, automatic approval continuation and combined feature MR |
| M01 | IdP/Teams MVP route | Later | Verified identity mappings and signed/correlated human responses |

## Required escalations

- Repository protection settings: available connector does not expose a branch-rules administration operation. Owner must confirm required human review and Quality check enforcement, or provide an authorised management path.
- GitLab account membership and CI runner/registry access are unverified. Do not treat copied usernames or syntactically valid YAML as active protection.
- A private vulnerability reporting channel and original-code licence choice are still owner decisions.
- Live AgentCore/Kiro/GitLab access is not present in this environment. Continue local work; request the specific missing capability when its live gate is reached.

## Verification record

- Before this milestone: 29 local tests, Ruff lint/format, size, documentation and graph checks passed. These counts describe tooling, not runtime behaviour.
- Foundation milestone results are recorded below when completed. The baseline source is imported; no AWS deployment is claimed.

## Foundation evidence update

- Staged knowledge bypass, deletion and non-regular-entry regressions pass. Pre-commit inspects the index, not unstaged files.
- uv 0.11.33 and Python 3.11.14 were obtained and verified; locked sync, offline sdist/wheel build and isolated offline wheel install/import passed locally. Both CI adapters use the same Make entry point and preserve reports.
- GitHub action commit references and the GitLab Python manifest digest were resolved from upstream. Runner/apt prerequisites and bootstrap remain non-hermetic inputs; GitLab runner execution is pending.
- UBS v5.3.13 at the configured SHA completed against five first-party Python files. A missing Git subprocess deadline was fixed and regression-tested. Residual warnings/information are dispositioned in [the report](reviews/ubs-baseline.md); this is not a clean-code claim.
- The logo and two README diagrams were rendered and inspected. The concurrency footer overlap was corrected. RC3.1a Chromium layout and interaction smoke checks now pass; see reviews/rc31a-layout.md.
- Current test and remote-head results are recorded in the PR/issue after the final run. [Tracking issue #2](https://github.com/j3brns/ambient-engg-cell-public/issues/2) links this ledger.

- Fresh-agent review recovered the plan, scope and commands without chat context; authority precedence corrected and SESSION_HANDOVER.md added. A verified normal clone now provides local ancestry; the earlier connector-only checkout limitation is resolved.
- RC3.1a decisions are merged into their owning chapters; no prepended panel remains. Earlier Chromium archive downloads failed; a subsequent local Chromium rendering/check pass is recorded in reviews/rc31a-layout.md.

## Development delegation update

The lightweight [work-package convention](WORK_PACKAGES.md) separates contributor assignment/receipts from application concurrency. Writer isolation requires separate Git indexes; read-only review uses a fixed candidate. K02 still owns runtime claim/fencing implementation. This convention adds no scheduler or automated receipt validator.

- Contributor policy and work-package tooling apply to ongoing maintenance as well as initial development. Application runtime controls remain separately specified, implemented and verified; scaffold completion does not complete K02.

- Added agent-rule acceptance: structural tests in the existing test suite and an independent >=18/20 semantic review with no critical defects. The semantic review is procedural, not automatically enforced by CI.

- 25 October 2026: removed duplicated policy from QUALITY/HANDOVER; three fresh-agent decision trials passed; independent editorial review 19/20 with no critical defect. See [trial evidence](reviews/agent-behaviour.md); runtime execution and remote acceptance are not established.

## Ambient ingestion execution

[The ingestion plan](AMBIENT_INGESTION_PLAN.md) owns package dependencies, evidence contracts, go/no-go gates and recovery. G5 completes ingestion; G6 separately establishes live AWS reproduction.

## Active execution

The complete upstream `7b9e0f1b7d45ac4c704e6f40090d029323e43c79` is imported at remote commit `eecd3a80f856a176d050ae7fef56ad3fe5111d6d` through trusted workflow `40146876166`; a normal clone verifies the import. ADR 0012 records the import runner decision.

Original baseline observations: backend 12 pass; agent 10 pass/1 live guardrail skip; frontend legacy lint 81 errors; offline CDK synthesis 205 resources with 1 nag error. These are historical characterisation, not current acceptance.

The PR #5 candidate reported backend 97 pass, agent 23 pass/zero skipped, frontend lint/build pass, and 12 Floci contracts pass against pinned 2.3.0 native execution. Frontend/backend/agent/infra modules meet the 500-line limit; root Ruff passes. Ten offline CDK tests retain the original 205 resource identities. All tests use mocks or emulation; none establishes AWS behaviour.

Independent review found and verified repair of the stale-checkpoint replay and version-metadata findings. PR #5 is merged. Its final head `83059e102ac0bc2a64407f1bc78e0d00d043c537` passed [Quality run 40149416374](https://github.com/j3brns/ambient-engg-cell-public/actions/runs/40149416374) and [mocked reproduction run 40149416424](https://github.com/j3brns/ambient-engg-cell-public/actions/runs/40149416424); fresh independent reproduction supported G5 acceptance. These results belong to that ingestion candidate, not phase R. G6 remains unexecuted and outside the authorised no-AWS scope.

## Maintained architecture execution — phase R

Phase R is a separate architectural refactor after merged PR #5. [The plan](AMBIENT_INGESTION_PLAN.md#phase-r--maintained-application-architecture) owns packages and closure gates; [source reconciliation](reviews/maintained-source-reconciliation.md) records the three supplied inputs and their limits. The maintained application now lives in src/ambient_cell with a pure domain, injected job effects, AWS composition and a separate framework agent. Frontend and CDK/deployment assets have root owners; original source remains in history, not a duplicate runtime. Root uv.lock replaces duplicated Python manifests. ADR0015 records the decision and intentional defect corrections.

Local integrated runtime evidence: 194 platform checks, 13 offline CDK checks, 57 agent checks, installed entrypoints with SDK HTTP denied, and the enforced core coverage floors. The last critical-core measurement is 91.67% branch-only and 93% combined; full legacy/runtime coverage is reported separately. Current candidate counts and input hashes belong to the maintained-refactor receipt, not the older ingestion receipt. Native frontend formatting/lint/build and four browser scripts are required, with screenshots retained by CI. Pinned UBS now covers the actual application and deployment Python; all findings require the linked independent disposition rather than a clean claim.

R0–R4 implementation is complete. R5 acceptance is determined by the fixed-candidate independent review and current Quality/runtime/image checks on the maintained-refactor pull request. Missing or failed checks still prevent acceptance; a candidate is not merged automatically. Kiro and live AWS remain separate.


### Phase R delivery evidence

[The maintained-refactor review](reviews/maintained-refactor.md) and [machine receipt](evidence/maintained-refactor.json) record independent clean reproduction and passing source-candidate GitHub Quality, runtime, Floci, frontend and network-disabled image checks. R0–R4 are implemented; R5 has independent source evidence and published CI. PR #6 carries the maintained implementation for human review. Its current head’s checks govern final acceptance, including documentation-only close-out; no old badge is substituted. The implemented scope is the maintained-baseline refactor; later Kiro and live AWS milestones remain separate.

### Blueprint opening layout correction · 25 October 2026

Opening prose wraps beside the logical-flow SVG on desktop and stacks below 1100px. Text and SVG preservation checks, documentation guard and knowledge check passed. See [layout review](reviews/rc31a-layout.md); browser verification and remote CI remain pending for this candidate. No application milestone changed.

### Strict rule audit · 25 October 2026

[The audit](reviews/rule-compliance-audit.md) assesses main70a21a1. Fresh automated quality and installed runtime gates pass. Full repository rule sign-off is withheld pending reconciliation of current status records, visual acceptance of the merged blueprint wrap and the expanded scanner disposition. [The receipt](evidence/rule-compliance-audit.json) records local evidence digests and limitations. This entry does not retroactively accept earlier claims or assert live deployment.
