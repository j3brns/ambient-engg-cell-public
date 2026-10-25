# Development work packages

Use this procedure when delegating repository development or maintenance to agents. Product execution contracts belong in DESIGN.md.

## Assignment contract

Copy this template into the issue, PR description or a linked development record before implementation. Agree observable acceptance criteria; revise scope explicitly rather than silently changing the target.

```yaml
id: DEV-0042
objective: Observable result
exclusions: Explicit boundaries
inputs: [requirement or ADR links, starting revision]
owner: Assigned writer
workspace: Separate worktree or clone path
branch: Unique development branch
allowed_scope: [owned files or components]
acceptance:
  - Observable outcome and relevant check
integration_owner: Named coordinator
```

A stable work-package ID supports handover. A unique suffix may distinguish retries or workspace names; a UUID does not grant ownership or prevent conflicting edits. No runtime leases, claim service or new contract framework are required for this development process.

## Completion receipt

Append a concise receipt when handing back the work:

```yaml
work_package: DEV-0042
candidate: Full commit SHA
outcome: passed | failed | blocked | needs_decision
checks:
  - criterion: Acceptance criterion
    command_or_review: Actual command or review method
    result: Actual outcome
    evidence: CI run, retained log or review link
changes: Brief description
limitations: Unverified behaviour and residual risks
reviewer: Independent reviewer and review reference
```

The alternatives above describe permitted values, not executable YAML validation. Have an independent reviewer assess the receipt; no automated schema or receipt enforcement is implemented. A receipt is a completion claim, not merge authorisation. The verifier compares each agreed criterion with the candidate and evidence. Missing, skipped, cancelled or stale required checks prevent a pass. A blocked external check remains blocked, even when local tests pass. Record residual risks separately from the outcome.

If no commit exists, identify the exact staged snapshot or patch digest and label all evidence local/provisional. Do not invent a SHA or claim protected acceptance. Record command, environment and retained result references so the next agent can inspect the evidence. A changed candidate requires fresh acceptance; protected remote CI and human review govern merge.

## Isolation and integration

Every concurrent writing agent uses a separate worktree or clone, branch and Git index. Disjoint file allocation in a shared checkout is insufficient: staging, resets, formatters and generated files still collide. Read-only reviewers may share a checkout provided its candidate remains fixed during review. Otherwise supply an isolated candidate checkout.

One coordinator owns the integration branch and workspace lifecycle. Record the assigned workspace/branch before starting; check for existing paths/branches and never reset or delete an occupied workspace to reuse its name. After interruption, preserve changes and explicitly reassign ownership before resuming. Never remove another agent's worktree while it may still be active.

Allocate shared outputs such as lockfiles and the knowledge graph to one integration owner. Integrate candidates serially, resolve conflicts at the owning component, regenerate shared outputs and verify the combined candidate. A clean textual merge does not establish behavioural compatibility. A moved base or revised candidate requires reassessment of affected evidence.

See [agent rules](../AGENTS.md), [quality checks](QUALITY.md) and [handover](SESSION_HANDOVER.md).

## Linux commissioning reporting · 25 October 2026

Starting revision: `13294734439fc819a00139eec5cbfe10f8911721`. Root owns serial integration in `/home/julesb/ambient-engg-cell-public`, branch `review/linux-commissioning-reporting`, shared outputs and combined verification. Every writer has a separate worktree, branch and Git index. No cloud mutation, PR merge, namespace bypass or Windows portability work is authorised.

| ID / owner | Workspace / branch | Owned scope | Observable acceptance |
| --- | --- | --- | --- |
| REP01 / reporting | `/home/julesb/ambient-reporting` · `work/reporting-core` | Delivery/reporting owner, focused core tests, QUALITY | Durable sanitized operation JSON across preparation, create/delete, timeout and diagnostic-read failures; original failure preserved; unknown outcomes incomplete |
| ADP01 / adapters | `/home/julesb/ambient-adapters` · `work/reporting-adapters` | GitHub/GitLab adapters, adapter tests, DEVELOPMENT/GITLAB | Both providers retain preparation and pre-execution/sign-in failures; verify success cannot imply deployment success |
| DOC01 / docs | `/home/julesb/ambient-docs` · `work/commissioning-docs` | IMPLEMENTATION_PLAN, RUNBOOK, SESSION_REVIEW, SESSION_HANDOVER | Supplied Windows-only findings reconciled into existing owners, historical evidence distinguished from refreshed Linux checks; explicit approval sequence retained |

Receipts and independent fixed-candidate review will be recorded here after serial integration. Local checks remain provisional; protected remote CI and human review govern merge.
