# Start with the workspace

Ambient Engineering Cell is a team workspace built on the AWS ambient-agent baseline. It retains agent registration, signals, scheduled and queued jobs, conversations and human handovers. The engineering extension is designed to turn authorised work into reviewable changes using Kiro on AgentCore.

![Signals and people submit work to a shared workspace. A queue and worker route it to a registered agent, and people can respond at a handover.](../docs/img/ambient-overview.svg)

[Editable Draw.io overview](../docs/img/ambient-overview.drawio) ? [Detailed job architecture](../docs/DESIGN.md)

## What exists today

The maintained baseline has installed Python application boundaries, a frontend, infrastructure and deployment assets, and mocked or locally emulated verification. Local checks and CI do not establish a deployed AWS service.

The hosted Kiro route, durable engineering progression, target GitLab delivery and team Kanban extension are subsequent milestones. The [implementation ledger](../docs/IMPLEMENTATION_PLAN.md) records current evidence and blockers in the repository.

## Choose a route

- Read the [interactive blueprint](blueprint.md) for the whole design.
- Read the [team brief](../docs/BRIEF.md) for requirements and scope.
- Read the [architecture](../docs/DESIGN.md) for application contracts and boundaries.
- Use [development guidance](../docs/DEVELOPMENT.md) to build and check the maintained code.

Contributor rules and application controls are separate. Passing a development gate does not implement a runtime permission, claim or recovery mechanism.
