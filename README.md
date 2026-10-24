<p align="center"><img src="docs/img/logo.svg" width="112" alt="Ambient Engineering Cell: independent work converging on a verified change" /></p>

# Ambient Engineering Cell

A team workspace based on the AWS ambient application: signals create durable jobs, agents perform bounded work, and people answer questions or approve consequences. Kiro on Amazon Bedrock AgentCore adds a concurrent engineering route from authorised work to reviewed changes.

**Current status: design and quality scaffold, v0.1.** The baseline ambient application has been reviewed but not imported; its retained capabilities, Kanban extension, Kiro worker and delivery integrations are planned. There is no deployed engineering cell yet.

## What can I do today?

- **Explore the design:** read the [brief](docs/BRIEF.md), [technical specification](docs/DESIGN.md) or [interactive RC3.1a blueprint](docs/ambient-engineering-blueprint-rc-3-1a.html). Download the HTML and open it locally to use its interactive views.
- **Run the checks:** execute the documentation-guard tests and validate the files staged for your next commit.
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

GitHub hosts development of this service. The target repositories, CI and merge requests are in **on-premises GitLab**. Production release remains a separate authorised process. The proposed foundation is a maintained derivative of the [AWS ambient sample](https://github.com/aws-samples/sample-ambient-agent); that source has been reviewed but not imported.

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

Use Python 3.11 or later and Git. From an authenticated checkout:

```bash
git clone https://github.com/j3brns/ambient-engg-cell-public.git
cd ambient-engg-cell-public
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
pre-commit install
python -m unittest discover -s tests -v
```

On Windows PowerShell, activate the environment with `.venv\Scripts\Activate.ps1` instead of `source`.

After staging the complete change:

```bash
python scripts/check_docs.py
pre-commit run --all-files
```

The hook reads **staged Git content**. Unstaged documentation cannot satisfy a staged source change. CI validates each commit independently and reruns the tests. It checks required documents, relevant substantive documentation updates and local Markdown targets. A reviewer must still check prose accuracy; editing a timestamp is not documentation completion.

## Quality and contribution

Fix the component that owns the behaviour and update its callers. Through v1, avoid compatibility shims, monkey patches and duplicate execution paths. Escalate a concrete constraint if the proper fix cannot be made. One writer owns a mutable branch; independent reviews inspect the exact revision being proposed.

The [quality guide](docs/QUALITY.md) explains why the rules exist. The approach was checked against [Modelo](https://gitlab.com/julianburns/modelo/-/tree/main), including its emphasis on current documentation, exact-revision evidence and clear capability limits. Catalogue-specific rules are not copied into this project.

## Current limits and next steps

Implemented: Python package scaffold, staged documentation guard, local tests and GitHub quality workflow. The baseline application import, live Kiro/AgentCore execution, Kanban UI, concurrent integration, GitLab access and corporate identity have not yet been verified or implemented in this repository.

The PoC design uses existing AWS credentials through a local helper and SES notifications where configured. The MVP adds corporate IdP browser sign-in and Teams interaction. Native terminal attachment is lower priority. **KiroCrew hosting is an optional later interactive route**, subject to the same job, identity and acceptance boundaries.

The first implementation milestone imports and verifies the baseline ambient application and records retained capabilities. The engineering feasibility milestone then proves hosted Kiro planning, concurrent isolated assignments, recovery and private GitLab access. The [implementation backlog](docs/DESIGN.md#11-implementation-backlog-and-exit-gates) defines the exit evidence.

## Architecture decisions

The [ADR index](docs/adr/README.md) records the reasons, alternatives and consequences behind the foundation, orchestration, concurrency, acceptance, identity and quality choices. Design acceptance is distinguished from implementation and live verification.

## Read more

- [Agreed brief and open environment checks](docs/BRIEF.md)
- [Architecture, contracts and verification matrix](docs/DESIGN.md)
- [Developer setup and documentation ownership](docs/DEVELOPMENT.md)
- [Quality rules and review process](docs/QUALITY.md)
- [Contributor and agent instructions](AGENTS.md)

The repository licence for original project code remains undecided. Public visibility alone does not grant reuse rights; any imported upstream code must retain its own licence notices.

## Curated project context

The [OKF knowledge bundle](knowledge/index.md) preserves sourced project understanding, corrections and a dated handover. It follows an LLM Wiki maintenance approach; the graph is generated from the pages. Initial pages are draft, not human-verified. Read the [curation contract](knowledge/concepts/curation.md) before proposing updates.

Agent context: [shared rules](AGENTS.md), [OKF decision](docs/adr/0008-curated-okf.md) and [code navigation/index options](docs/CODE_CONTEXT.md). Claude Code uses CLAUDE.md to import the shared rules.

Implementation guidance: [coding standards](docs/CODING_STANDARDS.md). Python changes require Ruff lint/format, tests and current documentation.

Convenience entry point: `make check` after staging the change (GNU Make required). Direct commands remain documented for other environments.

GitLab users: [repository scaffold and activation guide](docs/GITLAB.md). Configuration is prepared; target-instance execution remains unverified.

Delivery bootstrap: native Git plus gh on GitHub before the PoC; native Git plus glab for the GitLab PoC. See [the adapter decision](docs/adr/0010-git-provider-cli.md).
