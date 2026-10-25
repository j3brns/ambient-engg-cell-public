# Contributing

Start with README.md, [shared agent rules](AGENTS.md), [coding standards](docs/CODING_STANDARDS.md) and the [implementation plan](docs/IMPLEMENTATION_PLAN.md). Work on a topic branch and open a PR/MR linked to the relevant work item. One writer owns each mutable branch; reviewers stay independent of the change they assess.

## Before committing

Use the locked environment and commands in [development](docs/DEVELOPMENT.md). Run the relevant narrow checks first, then the complete quality entry point. Stage owning documentation, source and generated knowledge graph together. Pre-commit checks the index; CI checks the proposed commit history. Do not bypass a gate to obtain a green result.

Explain the problem and resulting behaviour in the PR, with commands actually run, outcomes and remaining limits. A passed unit suite does not prove live AWS, Kiro or GitLab integration. Check both GitHub and GitLab CI when tooling or gates change.

## Review and acceptance

Human CODEOWNER review applies to code, contracts, workflows and documentation. Required remote checks must pass on the exact current head; a new commit invalidates earlier acceptance evidence. Owners must separately configure branch protections and required checks. A CODEOWNERS file by itself does not enforce review. Routine agents do not merge or change protection settings.

For a material architectural choice, add or supersede a [Y-statement ADR](docs/adr/0000-adr-convention.md). Keep the implementation plan and [current knowledge context](knowledge/context/current.md) accurate as milestones finish. Avoid duplicating the plan in the wiki: link to it and state the current scope.
