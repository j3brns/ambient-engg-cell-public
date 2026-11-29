# Contributing

Start with README.md, [shared agent rules](AGENTS.md), [coding standards](docs/CODING_STANDARDS.md) and the [implementation plan](docs/IMPLEMENTATION_PLAN.md). Work on a topic branch and open a PR/MR linked to the relevant work item. One writer owns each mutable branch; reviewers stay independent of the change they assess.

## Task provenance pilot

Set up the pinned `tk` CLI with [development setup](docs/DEVELOPMENT.md#locked-setup). Keep pilot task status, dependencies, decisions and handover notes in tracked `.tickets/` files. Use [work packages](docs/WORK_PACKAGES.md) for assignments outside the pilot. The implementation ledger owns milestones and release gates. OKF curates reusable lessons with links back to evidence.

1. **Assign.** The coordinator records the owner, base SHA, objective and observable acceptance before dispatch. Each owner writes their assigned ticket. Use `tk ready` for discovery and check status before assignment because it can include in-progress work.
2. **Review.** Link the ticket ID in the PR. Add a dated ticket note with the candidate SHA, commands actually run, outcomes, and blockers or limits. Link check runs or retained evidence. A note commit can refer to a previously tested SHA. Source edits require fresh evidence.
3. **Close.** After the required review and checks, record the merged SHA and CI links. Keep release or live acceptance open until its evidence exists. The coordinator records closure and stops parallel edits to that ticket.

## Before committing

Use the locked environment and commands in [development](docs/DEVELOPMENT.md). Run the relevant narrow checks first, then the complete quality entry point. Stage owning documentation, source and generated knowledge graph together. Pre-commit checks the index; CI checks the proposed commit history. Do not bypass a gate to obtain a green result.

Explain the problem and resulting behaviour in the PR, with commands actually run, outcomes and remaining limits. A passed unit suite does not prove live AWS, Kiro or GitLab integration. Check both GitHub and GitLab CI when tooling or gates change.

## Review and acceptance

Human CODEOWNER review applies to code, contracts, workflows and documentation. Required remote checks must pass on the exact current head; a new commit invalidates earlier acceptance evidence. Owners must separately configure branch protections and required checks. A CODEOWNERS file by itself does not enforce review. Routine agents do not merge or change protection settings.

For a material architectural choice, add or supersede a [Y-statement ADR](docs/adr/0000-adr-convention.md). Keep the implementation plan and [current knowledge context](knowledge/context/current.md) accurate as milestones finish. Avoid duplicating the plan in the wiki: link to it and state the current scope.
