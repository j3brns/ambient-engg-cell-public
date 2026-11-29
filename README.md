<p align="center"><img src="docs/img/logo.svg" width="112" alt="Ambient Engineering Cell: independent work converging on a verified change" /></p>

# Ambient Engineering Cell

[Git clone URL](https://github.com/j3brns/ambient-engg-cell-public.git) · [Published documentation](https://j3brns.github.io/ambient-engg-cell-public/)

A team workspace based on the AWS ambient application: signals create durable jobs, agents perform bounded work, and people answer questions or approve consequences. The planned Kiro route on Amazon Bedrock AgentCore adds concurrent engineering from authorised work to reviewed changes.

**Current status: deployed sandbox infrastructure; agent-feature activation under review.** Authenticated read-only smoke passed on the deployed rehearsal. Agent execution remains disabled pending the reviewed operational release. The reviewed release workflow uses local SSO and bounded action roles; the [runbook](docs/RUNBOOK.md#repository-managed-operational-features) owns prepare, plan, apply and verify steps for both CI providers. The [implementation ledger](docs/IMPLEMENTATION_PLAN.md) distinguishes deployed evidence, source checks and outstanding acceptance. Kanban and Kiro integrations remain planned.

## How Ambient work flows

![S3 uploads and schedules feed policy-controlled jobs. Registered agents run bounded work, then people can answer questions or review results. Teams can start with a local workflow and give a durable implementation its own owner and support.](docs/img/ambient-overview.svg)

[Editable Draw.io overview](docs/img/ambient-overview.drawio) · [Technical design](docs/DESIGN.md)

The shared AWS foundation provides signals, jobs, the agent registry and human handovers. Teams can use it to try a local helper or lightweight automation in their own repository or workspace. A workflow that becomes a recurring dependency or needs ongoing support warrants a team-owned implementation with an explicit maintainer and release process. That implementation can stay in a separate repository or service while reusing the shared foundation.

## What can I do today?

- **Explore the design:** read the [brief](docs/BRIEF.md), [technical specification](docs/DESIGN.md) or [interactive RC3.1a blueprint](docs/ambient-engineering-blueprint-rc-3-1a.html). Download the HTML and open it locally to use its interactive views.
- **Run the application checks:** use make check, make runtime-check and the documented frontend/Floci gates. These exercise the maintained package, not only documentation tooling.
- **Contribute:** work on a topic branch, update the affected documentation and submit a pull request under the [engineering rules](AGENTS.md).

## Baseline ambient capabilities

Retain the baseline application as the foundation: agent registration, S3 upload signals, scheduled jobs, queued execution, job views, standalone chat, job chat and human interruption/resumption. Correct its execution defects without dropping those capabilities. A signal observes a change; policy decides whether to create, queue or continue authorised work. Observation alone grants no execution authority.

The initial sensors are the baseline S3 and scheduled routes. Repository, pipeline and external-board sensors are additional adapters. GitLab is the target Git and delivery service; its issue tracker is not required.

## Engineering extension

A card moved to Ready selects **plan only** or **plan and execute**. Plan-only work stops for approval; approving that version queues implementation. Kiro can break an authorised feature into dependent assignments. Independent assignments run concurrently, including against the same repository.

Each assignment gets a separate AgentCore session, clone and branch. A dedicated integration stage combines the resulting commits, checks the combined revision and prepares one merge request per feature per repository. Questions and review decisions stay attached to the card. Bounded repair handles failed checks; unresolved decisions return to the team.

![Proposed concurrent feature delivery: two isolated assignments join at integration before one merge request](docs/img/concurrent-delivery.svg)

*Proposed workflow. Parallel implementation and serialised integration are selected design methods; they have not yet been demonstrated in a live cell.*

## Architecture and authority

The baseline signal and agent-registration services feed jobs and conversational routes. Step Functions owns durable job progression in the adapted design. The job service owns versioned records, claims and decisions. Kiro performs the coding loop inside a bounded assignment; its native workflows and subagents do not replace the platform's approval or acceptance decisions.

![Proposed ambient architecture connecting signals, job admission, human interaction, registered agents and the Kiro engineering route](docs/img/architecture.svg)

*Proposed architecture. Corporate, team and repository guidance is pinned per job. Publication authority and independent acceptance remain outside agent-editable state.*

GitHub hosts development of this service. The target repositories, CI and merge requests are in **on-premises GitLab**. Production release remains a separate authorised process. The foundation is a maintained derivative of the [AWS ambient sample](https://github.com/aws-samples/sample-ambient-agent); the pinned original remains attributable through Git history and notices.

## Understand the work

| Term | Meaning |
| --- | --- |
| Card / job | The durable piece of work with an owner, scope and execution mode |
| Plan | A versioned proposal for tasks, dependencies and acceptance criteria |
| Assignment | A bounded unit of engineering work, normally in one repository |
| Attempt | One execution of an assignment with a deadline and generation |
| Integration | Combining child revisions and checking the resulting feature revision |
| Evidence | Check results tied to the exact revision and acceptance profile |

A successful agent execution is not acceptance. **Done provisionally means the merge request has merged**, while a child can be Integrated into its parent's recorded revision. See the [completion convention](docs/BRIEF.md#4-working-completion-convention).

## Develop and verify

The locked development/CI baseline is Python 3.11.14 and uv 0.11.33. Use Linux or WSL for the complete scanner gate, with Git, Bash, jq, ripgrep, timeout and GNU Make available.

```bash
git clone https://github.com/j3brns/ambient-engg-cell-public.git
cd ambient-engg-cell-public
make setup
# Stage the complete change, then:
make check
```

The full gate includes an offline package build and a pinned UBS scan. Reports are retained for review; scanner findings are not a clean-code attestation. See [setup and platform limits](docs/DEVELOPMENT.md).

The hook reads **staged Git content**. Unstaged documentation cannot satisfy a staged source change. CI validates each commit independently and reruns the tests. It checks required documents, relevant substantive documentation updates and local Markdown targets. A reviewer must still check prose accuracy; editing a timestamp is not documentation completion.

## Quality and contribution

Fix the component that owns the behaviour and update its callers. Before v1, avoid compatibility shims, monkey patches and duplicate execution paths. Escalate a concrete constraint if the proper fix cannot be made. One writer owns a mutable branch; independent reviews inspect the exact revision being proposed.

The [quality guide](docs/QUALITY.md) explains why the rules exist. The approach was checked against [Modelo](https://gitlab.com/julianburns/modelo/-/tree/main), including its emphasis on current documentation, exact-revision evidence and clear capability limits. Catalogue-specific rules are not copied into this project.

## Current limits and next steps

Implemented and locally checked: the imported baseline application, execution repairs, quality tooling and mocked/emulated reproduction. Phase R separately verifies the maintained layout, package installation, dependency boundaries and source scanning. Live Kiro/AgentCore execution, Kanban UI, concurrent integration, GitLab access and corporate identity remain unverified.

The PoC design uses existing AWS credentials through a local helper and SES notifications where configured. The MVP adds corporate IdP browser sign-in and Teams interaction. Native terminal attachment is lower priority. **KiroCrew hosting is an optional later interactive route**, subject to the same job, identity and acceptance boundaries.

Current maintained-refactor acceptance is governed by [phase R](docs/AMBIENT_INGESTION_PLAN.md#phase-r--maintained-application-architecture) while preserving the accepted local baseline. The later engineering feasibility milestone proves hosted Kiro planning, concurrent isolated assignments, recovery and private GitLab access. The [implementation backlog](docs/DESIGN.md#11-implementation-backlog-and-exit-gates) defines the exit evidence.

## Architecture decisions

The [ADR index](docs/adr/README.md) records the reasons, alternatives and consequences behind the foundation, orchestration, concurrency, acceptance, identity and quality choices. Design acceptance is distinguished from implementation and live verification.

## Where things belong

This map identifies content responsibility; CODEOWNERS identifies reviewers. Update the owning file and link it from summaries.

| Content | Authoritative location |
| --- | --- |
| Agent engineering policy, including maintenance | [AGENTS.md](AGENTS.md) |
| Product requirements | [BRIEF.md](docs/BRIEF.md) |
| Application contracts | [DESIGN.md](docs/DESIGN.md) |
| Design decisions and trade-offs | [ADRs](docs/adr/README.md) |
| Setup and verification procedures | [DEVELOPMENT.md](docs/DEVELOPMENT.md) and [QUALITY.md](docs/QUALITY.md) |
| Coding conventions | [CODING_STANDARDS.md](docs/CODING_STANDARDS.md) |
| Agent assignment and evidence templates | [WORK_PACKAGES.md](docs/WORK_PACKAGES.md) |
| Work, progress and blockers | [IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md) |
| Ambient ingestion packages and go/no-go gates | [AMBIENT_INGESTION_PLAN.md](docs/AMBIENT_INGESTION_PLAN.md) |
| Session learning and improvement backlog | [SESSION_REVIEW.md](docs/SESSION_REVIEW.md) |
| Current resumption state | [SESSION_HANDOVER.md](docs/SESSION_HANDOVER.md) |
| Sourced context and derived graph | [knowledge/index.md](knowledge/index.md) |

Keep the engineering scaffold small: repository policy in AGENTS.md, procedures in their owning documents, deterministic checks in scripts/tests and the same check commands in both CI adapters. Add a repo-local skill only for a demonstrated recurring workflow; keep its detailed references out of the always-loaded rules. This follows OpenAI's [maintenance exemplar](https://developers.openai.com/blog/skills-agents-sdk), adapted to our existing files. No repo-local workflow skills are installed yet.

The repository licence for original project code remains undecided. Public visibility alone does not grant reuse rights; any imported upstream code must retain its own licence notices.

## Curated project context

The [OKF knowledge bundle](knowledge/index.md) preserves sourced project understanding, corrections and a dated handover. It follows an LLM Wiki maintenance approach; the graph is generated from the pages. Initial pages are draft, not human-verified. Read the [curation contract](knowledge/concepts/curation.md) before proposing updates.

Agent context: [shared rules](AGENTS.md), [OKF decision](docs/adr/0008-curated-okf.md) and [code navigation/index options](docs/CODE_CONTEXT.md). Claude Code uses CLAUDE.md to import the shared rules.

Implementation guidance: [coding standards](docs/CODING_STANDARDS.md). Python changes require Ruff lint/format, tests and current documentation.

Convenience entry point: `make check` after staging the change (GNU Make required). Direct commands remain documented for other environments.

GitLab users: [repository scaffold and activation guide](docs/GITLAB.md). Configuration is prepared; target-instance execution remains unverified.

Delivery bootstrap: native Git plus gh on GitHub before the PoC; native Git plus glab for the GitLab PoC. See [the adapter decision](docs/adr/0010-git-provider-cli.md).

Progress and evidence: [implementation ledger](docs/IMPLEMENTATION_PLAN.md). Contributors start at [CONTRIBUTING.md](CONTRIBUTING.md); sensitive reporting limits are in [SECURITY.md](SECURITY.md).

## Documentation site

Build the graphical documentation locally with `make docs-site`; then preview with `uv run --locked --extra docs zensical serve`. The site follows Symphonic's visual treatment with cinematic scenes, static editorial text and explanatory diagrams. Application guides and contributor policy have separate navigation. The interactive RC3.1a blueprint remains available as a standalone HTML page. Publishing configuration exists for GitHub and GitLab; a live site is not implied by a successful local build.
