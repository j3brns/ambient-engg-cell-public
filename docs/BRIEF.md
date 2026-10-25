# Team workspace brief

Version 0.1 · 24 October 2026 · Working design baseline

## 1. Purpose

Give one engineering team the baseline ambient application: signals, durable jobs, registered agents, chat and human handovers. Extend it with a simple Kanban engineering route that moves authorised work to reviewable software changes. Kiro runs remotely on AgentCore. Engineers can delegate work, answer questions and review evidence without keeping a laptop session alive.

This is a team workspace, not an organisation-wide platform or a multi-tenant product. Corporate standards are inherited inputs to the workspace.

## 2. Agreed requirements

| ID | Requirement |
| --- | --- |
| B01 | A Kanban work queue. Jira, GitLab or another source may supply cards; no tracker is an architectural prerequisite. |
| B02 | Ready has an explicit mode: plan only, or plan and execute. A configurable default may be supplied by the board. |
| B03 | Approval of a plan queues implementation automatically. Approval binds to a specific plan version. |
| B04 | One repository per executable card. Parent cards can group an outcome spanning repositories. |
| B05 | Concurrent work within the same repository is required, not a later extension. Assignments have isolated branches and working environments. |
| B06 | Kiro can propose a work breakdown and create child cards from an authorised plan. Independent children dispatch concurrently; dependent work waits. |
| B07 | A decomposed feature produces one combined merge request per repository. Unrelated cards produce separate merge requests. |
| B08 | An integration stage combines child changes and checks the resulting revision. Children must not write concurrently to the shared integration checkout. |
| B09 | Kiro may attempt bounded repairs for failed checks and integration conflicts. Scope changes or exhausted limits require human input. |
| B10 | Browser testing is available in the PoC where relevant, with screenshots and results retained as evidence. |
| B11 | Corporate, team and repository guidance form a versioned hierarchy. Mandatory constraints cannot be relaxed by a lower level. |
| B12 | Human permissions and workload permissions remain distinct. Initial human access uses the existing AWS login and IAM roles. |
| B13 | PoC browser access uses a local helper and the engineer's AWS credential profile. MVP uses corporate IdP browser sign-in. |
| B14 | Questions and approval requests appear on the workspace card. |
| B15 | PoC email notifications use SES, subject to confirming availability. MVP adds Teams interaction. |
| B16 | Terminal attachment is useful but lower priority. An embedded web terminal is not a PoC prerequisite. |
| B17 | Target code, CI and merge requests are in on-premises GitLab. This service's development repository is on GitHub for now. GitLab supplies Git/delivery, not a required issue tracker. |
| B18 | Retain baseline agent registration, S3 signals, scheduled jobs, queued execution, job views, standalone chat and job chat with human handovers. |
| B19 | Sensors observe events; signal policy filters, deduplicates and maps them to admitted jobs or continuations. A signal does not grant authority. |
| B20 | Kiro engineering extends the ambient application. Other registered-agent routes remain available, with their own permitted tools and outcomes. |

## 3. Scope and interaction

The workspace retains agent registration, signals, schedules, jobs and standalone/job chat. Its engineering view adds cards, plans, dependency relationships, running attempts, questions, check results and merge-request links. Engineering cards show repository, execution mode, accountable owner and current stage; general ambient jobs need no repository.

A plan-only card can investigate and produce a plan, but cannot implement until approval. A plan-and-execute card can proceed within its authorised scope. Creating children does not multiply permissions or the parent's budget.

Question responses supply information. Approval grants bounded authority. The user interface must display the distinction.

The proposed repository selector filters the board and job views; switching views must not change a running job's repository. Repository enrolment and the selector remain proposed UX details, not separately approved requirements.

## 4. Working completion convention

The team has not conclusively agreed the meaning of Done. Use this provisional convention in designs and prototypes:

- Plan review: a plan awaits a decision.
- Change review: a merge request and evidence await acceptance.
- Integrated: a child's revision has been included in its parent's integration revision.
- Done: the relevant merge request has merged.
- Closed: cancelled or declined, with a reason.

A completed execution is not the same as an accepted change. Review waits consume no Kiro process. A rejected or closed MR must not mark a card Done. A parent spanning repositories completes only when its required changes have been accepted.

## 5. Guidance and skills

Corporate configuration provides mandatory rules and approved capabilities. Team configuration provides reusable engineering skills, roles and workflows. Repository configuration describes architecture, build and test commands, and local conventions.

Resolve all three before execution. Record source versions and a digest. Children inherit the resolved configuration. Conflicting mandatory requirements block dispatch. Changes proposed by Kiro are reviewed for later runs rather than silently changing the current job.

Instruction precedence is not an enforcement mechanism. Destination permissions and runtime controls enforce authority outside agent-editable files.

## 6. PoC and MVP

| Concern | PoC | MVP |
| --- | --- | --- |
| Team access | Existing AWS login via local helper | Corporate IdP browser sign-in |
| Permissions | IAM principal mapped to workspace capabilities | Same capability model with federated user claims |
| Work intake | Baseline S3/scheduled signals and native jobs, plus engineering Kanban | Repository, pipeline and external-board adapters as needed |
| Execution | Retained baseline agent routes; concurrent Kiro engineering and child integration | Operational hardening and capacity tuning |
| Human input | Workspace card | Workspace plus authenticated Teams interaction |
| Notifications | SES if configured; otherwise workspace only | Teams, with optional email |
| Terminal | Native AgentCore attachment where feasible | Optional embedded terminal |
| Browser tests | Relevant web changes | Expanded protected acceptance coverage |

Native cards avoid requiring an external tracker. They supplement baseline S3/scheduled intake and do not replace the ambient signal model. The baseline is imported and locally reproduced; local checks do not establish deployed capability.

## 7. Open decisions and checks

| Item | Current position | Resolution |
| --- | --- | --- |
| Upstream reuse | Retain the baseline ambient application; extend with engineering | PR #5 completed local ingestion; phase R verifies maintained architecture before Kiro |
| Orchestration | Step Functions Standard owns durable progression; DynamoDB records and SQS dispatch | Verify callbacks, claims, waits and recovery |
| Compute isolation | Separate AgentCore sessions and independent clones selected | Verify isolated concurrent sessions and integration |
| Kiro authentication | Unresolved | Confirm supported headless access, entitlement and secret lifecycle |
| GitLab network | Unresolved | Prove private routing, DNS, CA trust and scoped credentials |
| Acceptance commands | Repository-specific | Define protected acceptance profiles for the first target repository |
| Numerical limits | Unresolved | Set team concurrency, per-job time/cost and repair limits before execution |
| Role mapping | IAM first agreed; exact role names proposed | Confirm federated principals and capabilities |
| SES | User believes it exists | Confirm region, sender identity and recipient eligibility |
| Browser mode | Automated testing agreed | Human preview routing remains optional and unconfirmed |
| Done | Merged, provisionally | Confirm during prototype review |

## 8. Non-goals

No production deployment authority, enterprise app store, organisation-wide tenant administration, unrestricted self-modification of governing skills, or automatic merge authority is included.

The brief does not promise uninterrupted processes across runtime replacement. Durable job records and artefacts provide recovery.

## RC3.1a decision update

Separate AgentCore sessions with independent clones are selected for concurrent execution. Worktrees are an alternative method, not a user preference or requirement. Step Functions Standard owns durable progression. Optional later KiroCrew hosting must preserve the job and acceptance contracts. See [RC3.1a HTML](ambient-engineering-blueprint-rc-3-1a.html) for the illustrated revision summary.

## Baseline scope correction

[ADR 0007](adr/0007-baseline-ambient.md) supersedes the earlier selective, coding-first interpretation of upstream reuse. Preserve the full baseline ambient capability set unless a concrete incompatibility is documented and escalated.

## Git provider bootstrap sequence

Use native Git for clone, fetch, branch, commit and push. The pre-PoC GitHub delivery adapter uses gh; the PoC on-premises GitLab delivery adapter uses glab. Provider-specific commands remain behind explicit operations; constrained publication owns mutation credentials. These application adapters are planned, not implemented by the CI scaffold. See [ADR 0010](adr/0010-git-provider-cli.md).

## 9. Current engineering milestone

Phase R reorganises the maintained baseline without adding Kiro or contacting live AWS. Pure domain decisions, injected platform services and the baseline framework agent have distinct ownership; frontend, infrastructure and deployment assets remain explicit delivery surfaces. Preserve every retained baseline route and its wire/storage contracts. [The ingestion plan](AMBIENT_INGESTION_PLAN.md#phase-r--maintained-application-architecture) owns closure evidence; [source reconciliation](reviews/maintained-source-reconciliation.md) separates source guidance from verified capability.
