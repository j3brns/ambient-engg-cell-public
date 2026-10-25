# Maintained application refactor: acceptance evidence

The [machine receipt](../evidence/maintained-refactor.json) binds implementation inputs, source/scan hashes, tested local and remote identities, independent reproduction and CI artefacts. Local e2a8e932 and remote29cd91b share tree d888f39d. The PR workflow checked synthetic merge fff119f7; it is distinguished from the branch head rather than presented as the same commit.

| Gate | Result |
| --- | --- |
| Tooling / dependency / docs / OKF / package quality | 61 tests and full Make gate passed |
| Platform / infrastructure / agent | 194 / 13 / 57 passed; no live-test skips |
| Floci persistence/queue scenarios | 14 passed, real local SDK HTTP; scripted AgentCore |
| Native frontend | pinned formatter, ESLint, TypeScript/Vite build and four browser scripts passed; 15 UI assertions and three screenshots |
| Installed artefacts | all 45 runtime Python modules and MIT-0 notice; cold installed Lambda/agent imports outside checkout with SDK HTTP denied |
| Image | locked build and real /ping response with networking disabled |
| Critical policy/worker coverage | 91.67% branch-only; combined floor also passed |
| Source UBS | 70 Python files;12 critical-labelled,17 warnings,271 info; independently dispositioned, not suppressed or called clean |

Full legacy/runtime coverage remains lower and is recorded numerically in the receipt. Counts are inventories, not proof of untested behaviour. The independent reproducer used a fresh clone and fresh dependency environments, left source clean, repeated the source scan and compared all 70 inventory hashes. A separate semantic review found no concrete blocker and ran151 focused negative/recovery checks. Local Docker was unavailable; the remote image build and network-disabled smoke provide that evidence.

Source-derived defects were repaired at the owner: lazy STS composition, agent import order, bounded SimpleEval power, bounded HTTP/error responses, malformed request400s, ownership/checkpoint-only execution, idempotent admission writes and generated-cache exclusion. Actual CDK asset tests preserve all 45 source modules and package data, ignore generated files and change the hash when source changes. All205 resource identities/IAM remain covered by the prior normalized comparison and current infrastructure assertions.

The three supplied inputs are reconciled in [the source matrix](maintained-source-reconciliation.md); Symphonic contributor guidance is distinct from runtime controls. [ADR0015](../adr/0015-maintained-application.md) owns the maintained package and intentional cache-namespace cutover. [UPSTREAM.md](../../UPSTREAM.md) preserves provenance and licence verification without keeping a second runtime.

Passing source-candidate CI: [Quality40154223627](https://github.com/j3brns/ambient-engg-cell-public/actions/runs/40154223627), [PR runtime/image40154223597](https://github.com/j3brns/ambient-engg-cell-public/actions/runs/40154223597), [push runtime/image40154184728](https://github.com/j3brns/ambient-engg-cell-public/actions/runs/40154184728). These record the tested source candidate. Documentation close-out does not retroactively rewrite that identity; the current head of [PR #6](https://github.com/j3brns/ambient-engg-cell-public/pull/6) must pass its own checks before acceptance.

No live AWS, Kiro, target GitLab, model-quality or exactly-once effects claim is made. Notification configuration can still fail after its signal row is saved; queue acceptance can remain uncertain. The large frontend bundle warning and minor Respond-label wrapping are baseline presentation limits. Human review/merge remains separate from agent evidence.


## Current maintenance integration — 25 October 2026

Fixed code source410096c has fresh integrated local evidence:68 tooling tests;194 platform,13 infrastructure,95 agent and14 Floci contracts; installed calculator100% statement/branch coverage and core domain/worker91.67% branch coverage. Locked packaging, all45 installed runtime modules, SDK-denied cold imports, and canonical documentation-site generation/inventory/link checks pass. Floci used the candidate’s `.venv-runtime` with explicit loopback endpoint4591 and scripted AgentCore. Independent review reproduced60 calculator and7 import-diagnostic regressions and found no remaining concrete code blocker in the reviewed changes.

The calculator now bounds syntax/input, finite real/complex and integer results, compound response size and all diagnostic text. Receipt verification validates input before inventory and delays success/write until licence verification. The same source scan and independently replayed detector sites are dispositioned in [the UBS review](ubs-maintained.md); scanner labels are retained. Current-source and old refactor evidence remain distinct.

Plans share one progress ledger; operational instructions have one RUNBOOK owner, new Lambda material one OKF synthesis, and site staging derives its logo from the canonical asset. Extra pending review/receipt files were consolidated, not replaced with another reporting layer. Final remote CI must accept the published candidate. The changed blueprint expansion still needs regular HTTP browser review; no full visual/security/live-service sign-off is asserted. No live AWS/Kiro/GitLab checks ran.


### Example replacement supersedes calculator maintenance

The owner chose a standard-library text-inspection example. Calculator code, policy tests, dependency and its unmerged standalone ADR are removed; factory, example configuration and cold-import callers are migrated. Fresh checks cover68 tooling,194 platform,13 infrastructure,46 agent and14 Floci tests; site generation and packaging pass. The cold-import stage initially found a stale calculator reference; that owner was corrected and the installed SDK-denied probe passed. Independent replacement review passed17 focused cases with no concrete blocker. Full visual acceptance remains open and source-specific CI must accept the new candidate.
