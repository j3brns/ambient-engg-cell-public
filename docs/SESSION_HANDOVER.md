# Agent handover

Use [AGENTS.md](../AGENTS.md), [the plan](AMBIENT_INGESTION_PLAN.md#phase-r--maintained-application-architecture) and [the ledger](IMPLEMENTATION_PLAN.md). This file is resumption state, not another policy source.

PR #5 is merged at3416636fa9a96e20359063050ac210e22646e1e8. Phase R follows on refactor/maintained-application. Runtime code has one maintained implementation under src/ambient_cell; frontend, infrastructure and agent deployment assets have root owners. Historical source and MIT-0 notices remain verifiable through UPSTREAM.md. Kiro and live AWS are not part of this phase.

Use uv0.11.33 and Python3.11.14. make check uses the development environment; make runtime-check builds/reinstalls into a separate non-editable .venv-runtime so tooling sync cannot replace the tested package. Runtime suites execute in separate processes. make frontend-check requires an installed Chromium; make contract-check requires ready pinned Floci. See DEVELOPMENT.md for exact setup and network restrictions.

The integrated local runtime passes platform194, infrastructure13 and agent57 tests, installed Lambda/agent cold imports and the core coverage floors. UBS is now application-scoped, not six scaffold files; read its retained raw report and independent maintained disposition. Source/scan/candidate identities and limitations belong to the maintained-refactor receipt. The current pull request’s independent reproduction and Quality/runtime/image checks decide R5 acceptance; check them before resuming, publishing or claiming deployment. No old badge accepts a changed candidate.

The code corrects eager STS/import-order effects, malformed input500s, cached retry state mutation, unowned direct execution, calculator power bounds, HTTP deadlines and generated-asset contamination. No invocation lease, initial-message ordering, exactly-once effects, notification rollback or managed AWS delivery guarantee has been added. The existing signal row may persist if later notification setup fails. GitLab runner and live AgentCore/CLI deployment are unverified; inspect GITLAB.md and agent/README.md before their separate gates.

Before final handover parse pending learning in SESSION_REVIEW.md. Preserve another agent’s workspace and uncommitted work. The maintained branch is for review; human acceptance and merge remain separate from agent evidence.


## Published evidence

[PR #6](https://github.com/j3brns/ambient-engg-cell-public/pull/6) contains phase R. Source candidate 29cd91b/tree d888f39d passed Quality40154223627 and mocked runtime/image40154223597, including a real image /ping with networking disabled. Independent fresh reproduction passed all local gates and left source clean. Use [the review](reviews/maintained-refactor.md) and [receipt](evidence/maintained-refactor.json); verify the current PR head before claiming final acceptance. Documentation close-out changes no implementation inputs. The branch remains unmerged for human review.

Next knowledge curation must process KQ01 in knowledge/context/current.md: the user’s Lambda MicroVM sandbox article is queued, not yet ingested. Compare it with the existing AgentCore hosting synthesis before changing decisions.

## Documentation publication update

The graphical Zensical site uses canonical publication staging, original Symphonic video scenes and separate application/contributor navigation. Run make docs-site; see reviews/documentation-site.md and ADR0016. Local playback, scene switching, pause, reduced-motion and four-width checks passed. Pages deployment remains conditional on configured access policy and DOCS_PAGES_ENABLED. RC3.1a now includes the blended harness rationale and six qualified Kiro modes; its seven-chapter layout and prior interactions passed. Graphify remains A03, and Lambda MicroVM curation KQ01 remains queued. No live Kiro/GitLab/AWS proof is added.
