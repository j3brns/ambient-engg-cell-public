# Agent handover

Use [AGENTS.md](../AGENTS.md), [the plan](AMBIENT_INGESTION_PLAN.md#phase-r--maintained-application-architecture) and [the ledger](IMPLEMENTATION_PLAN.md). This file is resumption state, not another policy source.

PR #5 merged at `3416636fa9a96e20359063050ac210e22646e1e8`. Phase R merged through PR #6 at `6428483b759ee1e9b3cd0e5134bc0e6d7e30f6ea`; PR #7 merged the opening-diagram wrap at `70a21a19e7cb65624b776743aa9e5981bfe019d0`. The active work is closing the strict rule-audit findings, not repeating the structural refactor. Runtime code has one maintained implementation under src/ambient_cell; frontend, infrastructure and agent deployment assets have root owners. Historical source and MIT-0 notices remain verifiable through UPSTREAM.md. Kiro and live AWS are not part of this phase.

Use uv0.11.33 and Python3.11.14. make check uses the development environment; make runtime-check builds/reinstalls into a separate non-editable .venv-runtime so tooling sync cannot replace the tested package. Runtime suites execute in separate processes. make frontend-check requires an installed Chromium; make contract-check requires ready pinned Floci. See DEVELOPMENT.md for exact setup and network restrictions.

The integrated local runtime passes platform194, infrastructure13 and agent46 tests, installed Lambda/agent cold imports and the core coverage floors. UBS is now application-scoped, not six scaffold files; read its retained raw report and independent maintained disposition. Source/scan/candidate identities and limitations belong to the maintained-refactor receipt. Historical independent reproduction and Quality/runtime/image results remain bound to their recorded candidates. The [strict audit](reviews/maintained-refactor.md) retains its original decision; status and UBS findings are now remediated, with deployed desktop expansion/keyboard behaviour verified and compact/print acceptance still open; the [ledger](IMPLEMENTATION_PLAN.md) owns current closure evidence. No old badge or merged status accepts a changed candidate or proves deployment.

The code corrects eager STS/import-order effects, malformed input500s, cached retry state mutation, unowned direct execution, replacement of the calculator example, HTTP deadlines and generated-asset contamination. No invocation lease, initial-message ordering, exactly-once effects, notification rollback or managed AWS delivery guarantee has been added. The existing signal row may persist if later notification setup fails. GitLab runner and live AgentCore/CLI deployment are unverified; inspect GITLAB.md and agent/README.md before their separate gates.

Before final handover parse pending learning in SESSION_REVIEW.md. Preserve another agent’s workspace and uncommitted work. Use a clean branch for audit remediation. Human acceptance and merge remain separate from agent evidence.


## Published evidence

[PR #6](https://github.com/j3brns/ambient-engg-cell-public/pull/6) merged phase R at `6428483b759ee1e9b3cd0e5134bc0e6d7e30f6ea`. Source candidate 29cd91b/tree d888f39d passed Quality40154223627 and mocked runtime/image40154223597, including a real image /ping with networking disabled. Independent fresh reproduction passed all local gates and left source clean. Use [the historical review](reviews/maintained-refactor.md) and [receipt](evidence/maintained-refactor.json) for that candidate, and the [strict audit](reviews/maintained-refactor.md) for the later main revision. The receipt is not rewritten as current-main acceptance.

KQ01 and the supplied Lambda evolution commentary have one draft source record and synthesis in knowledge/blueprints/aws-lambda-execution-options.md. This curation does not adopt Lambda or change the AgentCore/Step Functions decisions; live validation remains separate.

## Documentation publication update

The graphical Zensical site uses canonical publication staging, original Symphonic video scenes and separate application/contributor navigation. Run make docs-site; see reviews/documentation-site.md and ADR0016. Local playback, scene switching, pause, reduced-motion and four-width checks passed. The public GitHub Pages site is published; its workflow still gates deployment on configured access policy and DOCS_PAGES_ENABLED. Target GitLab Pages execution remains unverified. RC3.1a includes the blended harness rationale and six qualified Kiro modes. Earlier seven-chapter layout and interaction checks passed; the merged expansion is verified at1363px with keyboard restoration; compact/print acceptance remains open. Graphify remains A03; KQ01 now has a draft sourced comparison, with no architecture adoption. No live Kiro/GitLab/AWS proof is added.

A2UI handover prototype U02 is queued in the existing implementation ledger. Begin with a mocked clarification form in Jobs; keep identity/state/approval controls application-owned. No A2UI dependency or skill loader is installed by this planning update.
