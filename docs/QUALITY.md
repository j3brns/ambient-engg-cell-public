# Quality verification

[AGENTS.md](../AGENTS.md) owns agent engineering policy. This document describes checks, review procedure and their limits. Setup and commands are in [DEVELOPMENT.md](DEVELOPMENT.md); coding conventions are in [CODING_STANDARDS.md](CODING_STANDARDS.md).

## Automated checks

The shared `make check` entry point runs Ruff lint/format, module size, unit tests, documentation, knowledge, offline package build and UBS. Both CI adapters invoke it. Their provider-specific activation and revision-range limits are documented in [GITLAB.md](GITLAB.md).

| Check | What it establishes | Limit |
| --- | --- | --- |
| Ruff | Configured lint/import/format checks; complexity <=10, branches <=12, statements <=50, f-string/logging and Bugbear rules | Semantic correctness requires review |
| Module size | First-party Python/TS/TSX modules <=500 physical lines | Size is not decomposition quality |
| Documentation guard | Required files, mapped substantive doc updates and relative Markdown links in index/commit range | Cosmetic prose can pass; accuracy requires comparison with behaviour |
| Unit tests | Asserted observable outcomes and failure boundaries | Mocks do not prove live integration |
| Knowledge validator | Project OKF v0.2 profile, source IDs, internal targets and deterministic graph freshness | Not a general OKF parser or factual verification |
| Offline build | Wheel and sdist construction with locked Python tooling | Runner/OS/bootstrap inputs are not fully hermetic |
| UBS | Non-empty selected inventory and consistent scanner summaries | Heuristic findings require disposition; not a vulnerability or clean-code attestation |

Pre-commit documentation and knowledge checks inspect staged content. Knowledge `--staged` reads regular index blobs and rejects unresolved/non-regular entries. CI checks every project first-parent commit against its first parent, including integration merges. Imported second-parent history retains its upstream documentation contract. Real-Git regressions cover both ordinary merges and unrelated subtree imports. CI checks committed content. Regenerate curated output with `python scripts/check_knowledge.py`; use `--check` for freshness or `--staged` for the index.

UBS pins and scope live in config/ubs.json; finding dispositions and the bounded-subprocess fix are recorded in [the baseline review](reviews/ubs-baseline.md). Isolated wheel installation/import passed locally but is not yet included in the package target. Frontend lint, coverage collection, vulnerability scanning and deployed integration testing remain outside the implemented gate.

## Review procedure

1. Contract: compare the candidate with requirements, selected interfaces and authority boundaries.
2. Implementation: inspect failures, concurrency, maintainability and documentation consistency.
3. Verification: inspect actual check results and independently assess residual limitations.

These are distinct reviews, not three repetitions of a test. Use [work packages](WORK_PACKAGES.md) for the assignment and completion receipt. Use [the rule-quality rubric](reviews/agent-rule-quality.md) when changing agent instructions: structural checks, independent >=18/20 review and no critical defect. Behavioural trials assess decisions separately from editorial scoring.

## Evidence navigation

[The implementation ledger](IMPLEMENTATION_PLAN.md) owns capability status and blockers. [The handover](SESSION_HANDOVER.md) owns current environment limits. [Session review](SESSION_REVIEW.md) owns pending learning. [ADR 00](adr/0000-adr-convention.md) defines decision authoring; [ADR 0008](adr/0008-curated-okf.md) records the knowledge choice. Do not duplicate their policy here.

The initial approach was compared with Modelo at `5ed75c2e42651c70101be77ebb155518914b9610`; catalogue-specific restrictions were not imported. See [the ambient source review](reviews/ambient-coding-standards.md) for baseline quality assessment. No baseline runtime import or deployment is established by these scaffold checks.

## Untouched upstream baseline

The pinned subtree is compared byte-for-byte and mode-for-mode with its source. Root pre-commit Ruff hooks exclude that unchanged snapshot; baseline backend/agent tests, frontend checks and explicit defect disposition run separately. This is a bounded import state, not a clean-code claim or a permanent exemption for extracted owned modules. The import workflow verifies provenance and preserves an authenticated Git bundle; its success does not establish application behaviour.

The separate ambient mocked workflow exercises real boto3/Powertools against Floci, with AgentCore scripted and SDK network access restricted to the local emulator. Strict expected failures identify known source defects; they do not satisfy G2. The first execution must validate the selected image digest; registry resolution alone is not execution proof.

Independent reproduction at tree 5833b2ae79ff71354ae123b4fd0822f517a0d67e passed root49, backend87, infrastructure10 and agent23 tests plus three mocked browser scripts. It exposed inherited tracked version-file mutation; Vite now owns output metadata, with a build-output revision/clean-source contract. GitHub source/Floci/frontend and Quality checks passed for remote72cc86d; a changed candidate requires fresh CI. UBS still scans only six scaffold Python files, reporting 7 warnings/13 info; this is not an application-wide scanner claim.
