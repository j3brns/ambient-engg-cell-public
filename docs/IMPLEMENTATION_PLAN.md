# Implementation plan and progress

Owner: project maintainer · Updated: 25 October 2026

This is the implementation ledger. ADRs own design decisions; the OKF corpus explains sourced context. Status means evidence is available, not merely a file exists. Initial scaffold PR #1 is merged. Foundation hardening PR #3 is merged. The latest owner instruction requires a clean branch for ingestion work; issue #2 tracks remaining gates.

| ID | Work | Status | Exit evidence / dependency |
| --- | --- | --- | --- |
| F01 | Baseline brief, ADRs, coding standards and both CI adapters | Implemented on review branch | Prior GitHub head 8aca24a passed Quality; current head must pass again |
| F02 | Curated OKF, AWS blueprint ingestion and deterministic graph | Implemented draft | Profile/freshness tests; no human factual verification asserted |
| F03 | Staged knowledge validation | Implemented; tested | Regression proves unstaged graph cannot conceal stale staged content |
| F04 | Locked environment, build and CI toolchain | Implemented; tested locally | Locked sync, reproducible commands, offline package build and immutable references where verified |
| F05 | Ownership and contributor/security guidance | Files implemented; enforcement pending | CODEOWNERS and guides; branch protection/required-check and target GitLab membership verification outstanding |
| F06 | Pinned UBS execution and reporting | Implemented; scanned with findings | Real non-empty scan, validated inventory/totals, raw reports and independent disposition; no fake clean claim |
| F07 | Foundation verification and documentation reconciliation | In progress | Full local checks + current remote CI; independent review of claims |
| A01 | Pinned intact import | Queued; G0 pending | AMB-00/01 and G1 in the ingestion plan |
| A02 | Reproduce, contract-test and extract baseline | Queued | AMB-02–09, G2–G6; Kiro remains separate |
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
- Foundation milestone results are recorded below when completed. No baseline application has yet been imported or deployed.

## Foundation evidence update

- Staged knowledge bypass, deletion and non-regular-entry regressions pass. Pre-commit inspects the index, not unstaged files.
- uv 0.11.33 and Python 3.11.14 were obtained and verified; locked sync, offline sdist/wheel build and isolated offline wheel install/import passed locally. Both CI adapters use the same Make entry point and preserve reports.
- GitHub action commit references and the GitLab Python manifest digest were resolved from upstream. Runner/apt prerequisites and bootstrap remain non-hermetic inputs; GitLab runner execution is pending.
- UBS v5.3.13 at the configured SHA completed against five first-party Python files. A missing Git subprocess deadline was fixed and regression-tested. Residual warnings/information are dispositioned in [the report](reviews/ubs-baseline.md); this is not a clean-code claim.
- The logo and two README diagrams were rendered and inspected. The concurrency footer overlap was corrected. RC3.1a Chromium layout and interaction smoke checks now pass; see reviews/rc31a-layout.md.
- Current test and remote-head results are recorded in the PR/issue after the final run. [Tracking issue #2](https://github.com/j3brns/ambient-engg-cell-public/issues/2) links this ledger.

- Fresh-agent review recovered the plan, scope and commands without chat context; authority precedence corrected and SESSION_HANDOVER.md added. Current local connector materialisation has no local commit ancestry, so remote head/CI evidence is checked through GitHub.
- RC3.1a decisions are merged into their owning chapters; no prepended panel remains. Earlier Chromium archive downloads failed; a subsequent local Chromium rendering/check pass is recorded in reviews/rc31a-layout.md.

## Development delegation update

The lightweight [work-package convention](WORK_PACKAGES.md) separates contributor assignment/receipts from application concurrency. Writer isolation requires separate Git indexes; read-only review uses a fixed candidate. K02 still owns runtime claim/fencing implementation. This convention adds no scheduler or automated receipt validator.

- Contributor policy and work-package tooling apply to ongoing maintenance as well as initial development. Application runtime controls remain separately specified, implemented and verified; scaffold completion does not complete K02.

- Added agent-rule acceptance: structural tests in the existing test suite and an independent >=18/20 semantic review with no critical defects. The semantic review is procedural, not automatically enforced by CI.

- 25 October 2026: removed duplicated policy from QUALITY/HANDOVER; three fresh-agent decision trials passed; independent editorial review 19/20 with no critical defect. See [trial evidence](reviews/agent-behaviour.md); runtime execution and remote acceptance are not established.

## Ambient ingestion execution

[The ingestion plan](AMBIENT_INGESTION_PLAN.md) owns package dependencies, evidence contracts, go/no-go gates and recovery. This ledger owns status. All AMB packages are queued; no source import, Floci execution or AWS reproduction is claimed. G5 completes ingestion; G6 separately establishes live AWS reproduction.

## Active execution

AMB-00 in progress: authentic local shallow commit/tree matched to GitHub; source pin/licence inspected. Baseline assessment in isolated checkout: backend 12 pass, agent 10 pass/1 live skip, frontend build passes, default lint fails ESLint config, legacy diagnostic has 81 errors/4 warnings; CDK offline synth succeeds but nag reports 1 error/3 warnings. These are preparation observations, not G2 acceptance. All tests are mocked/emulated; G6 is outside this run. ADR 0012 records the import runner decision.
