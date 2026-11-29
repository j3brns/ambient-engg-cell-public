---
id: pil-hdh2
status: closed
deps: []
links: []
created: 2026-11-29T01:36:05Z
type: task
priority: 1
---
# Require CI checks on GitHub main

Protect main with Quality and mocked reproduction so bypassing a local hook cannot bypass merge checks. Repository owner owns the settings decision.

## Acceptance Criteria

Exact check names are required and a failing disposable PR is demonstrably blocked from merging.


## Notes

**2026-11-29T01:36:05Z**

Intake: CTO review found green CI without required main checks. Starting evidence: e790364bb893890cae631d5c7252aea1016c11fe. Await coordinator assignment and repository owner approval for settings.

**2026-11-29T01:58:09Z**

Owner approved. GitHub main now requires Actions checks quality, agent-container, frontend, mocked-contracts and source-offline, including for admins. In disposable PR https://github.com/j3brns/ambient-engg-cell-public/pull/58, quality failed on the deliberately missing docs link (run 46213482631). GitHub reported the ready, conflict-free PR as BLOCKED. The probe was closed without merge and its remote branch removed.
