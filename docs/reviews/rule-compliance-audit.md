# Rule compliance audit — 25 October 2026

## Original decision: full sign-off withheld

Audited main commit `70a21a1` (merge of PR #7), in a separate worktree on `audit/refactor-rule-signoff`. This review applies to the inspected repository and observed checks, not every historical agent action or deployed behaviour. No runtime code was changed for this audit.

## Confirmed compliance

- One maintained runtime under `src/ambient_cell`; no executable upstream subtree remains. No maintained-source `sys.path` or `sys.modules` compatibility shim was found. The architecture dependency guard passes.
- `CLAUDE.md` imports `AGENTS.md`. The brief, design, ADR0015 and UPSTREAM distinguish application behaviour, contributor policy and provenance.
- Historical import verification passes for all 134 original files, modes and reachable history. `LICENSES/ambient-MIT-0.txt` matches the original notice and ships in installed packaging. It is retained provenance, not an obsolete implementation.
- Ruff lint and formatting pass (113 formatted files); size, dependency, documentation and deterministic knowledge guards pass. All 61 tooling tests pass.
- Fresh installed runtime suites pass: 194 platform, 13 infrastructure and 57 agent tests, with no skipped live test. Core branch-only coverage is 91.67%, above the required 85%. Installed Lambda/agent cold imports pass with SDK network denied.
- The full local Make quality gate passes using pinned uv 0.11.33 and the available pinned scanner prerequisites. Wheel verification finds all 45 maintained modules and the licence notice outside the checkout.
- Fresh UBS completes over 71 Python files: 12 critical-labelled, 17 warning and 277 informational findings. This establishes scan completion, not security clearance. Existing 70-file dispositions are historical; changed scope must be reconciled before a current finding-review claim.
- GitHub reports successful Documentation, Quality and Ambient mocked reproduction runs for PR #7 head `6edce31`: runs 40159204313, 40159204307 and 40159204390 respectively. These are PR-head results, not an inferred branch-protection or exact-main deployment certification.

## Findings preventing unrestricted acceptance

| Finding | Rule / evidence | Required closure |
| --- | --- | --- |
| Current resumption state is stale | AGENTS requires current docs/context. SESSION_HANDOVER says PR #6 remains unmerged; the plan, ledger and curated context still describe active/candidate review. GitHub confirms PR #6 merged as `6428483`. | Reconcile present-tense status across the owning records and regenerate the knowledge graph. Preserve historical receipts unchanged. |
| Latest visual correction lacks visual acceptance | QUALITY requires browser review separately from static validation. The opening-wrap review explicitly records browser verification pending. Passing source checks cannot establish readable wrapping or SVG legibility. | Inspect the merged layout at relevant desktop and small-screen widths; exercise navigation and print layout as applicable, and retain the observed outcome. |
| Current UBS scope exceeds the frozen disposition | Maintained-refactor receipt/disposition covers 70 files and 271 info; the current run covers 71 and 277 info. | Bind the current inventory to the prior scan, review the added/changed findings and record a current disposition. Do not suppress findings or describe the scan as clean. |

## Evidence boundaries

The older refactor receipt is deliberately revision-bound, not fraudulent or invalid merely because six recorded configuration/build files later changed. The later documentation build adds a maintained Python script. Historical evidence cannot on its own accept those subsequent changes.

Frontend browser contracts, Floci and container smoke were not freshly rerun in this local audit; the successful recent remote mocked workflow is separate evidence. Target GitLab, live AWS and Kiro remain unverified and outside this mocked phase. No statement here proves all possible dead code absent, historical workspace isolation, human review quality or protected-branch enforcement.

Retained local logs: `/tmp/ambient-rule-audit-check-full.log` and `/tmp/ambient-rule-audit-runtime.log`; current scanner outputs are under ignored `dist/quality/`. These are local working evidence, not durable remote artefacts. The checked-in audit receipt records their digests.

**Signed assessment:** maintained-package structure and the observed automated gates pass; whole-repository rule compliance is **not approved** until the three findings above close against a fixed candidate. This is an agent audit, not an independent security certification or human merge approval.


## Remediation follow-up

The original decision above is preserved for audited main `70a21a1`. Remediation proceeds through the current implementation ledger and existing reviews, with historical receipts unchanged. Current acceptance must be assessed on the combined remediation candidate; it is not inferred from PR merge or from the original checks.


Current follow-up: status/context reconciliation and UBS source/finding reconciliation are complete at local review level; concrete calculator and receipt defects have regression-tested fixes. [The maintained review](maintained-refactor.md#current-maintenance-integration--25-october-2026) records integrated results. Visual acceptance of the changed expansion remains open; exact-head CI and human acceptance remain separate. The original audit receipt and decision above are not rewritten as a clean or deployment certification.
