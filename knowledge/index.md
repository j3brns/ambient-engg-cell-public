---
{
  "okf_version": "0.2"
}
---

# Ambient engineering knowledge

Draft curated corpus. No human verification is asserted. Raw conversations and attachments are not distributed. Start with [overview](project/overview.md), [current context](context/current.md) and [curation rules](concepts/curation.md). The graph is a derived navigation view, not authority.

## Project

- [Ambient Engineering Cell](project/overview.md) — A baseline ambient team application extended with engineering delivery.
- [Requirements and authority](project/requirements.md) — Agreed behaviour, recommendations and remaining decisions.

## Architecture

- [Baseline ambient application](architecture/baseline.md) — Retain ambient capabilities as the enclosing system.
- [Kiro engineering route](architecture/engineering.md) — Concurrent bounded assignments extend the baseline ambient cell.
- [Team access and workload authority](architecture/identity.md) — Separate initiating people, workloads and delegated authority.

## Concepts

- [Curated content and working context](concepts/curation.md) — One OKF corpus maintained through an LLM Wiki workflow.
- [Evidence and learning](concepts/evidence-learning.md) — Inspectable receipts and reconciliation improve later work.

## Decisions

- [Scope evolution and superseded statements](decisions/evolution.md) — Preserve corrections rather than presenting earlier suggestions as agreement.

## Context

- [Current working context](context/current.md) — A dated handover with candidate-specific acceptance boundaries.

## Sources

- [AWS ambient article supplied by user](sources/ambient-article.md) — Signals, jobs, queue execution and human interruption.
- [Earlier context: curation and evidence](sources/earlier-context.md) — Limited recalled context from earlier project conversations.
- [Coding-agent hosting article supplied by user](sources/hosting-article.md) — AgentCore hosting, shell access and workspace continuity.
- [LLM Wiki pattern](sources/llm-wiki.md) — Maintenance workflow for a persistent compiled wiki.
- [Open Knowledge Format v0.2](sources/okf.md) — The external format specification used by this bundle.
- [Project session: 24 October 2026](sources/session-2026-10-24.md) — Sanitised curation of project decisions and corrections from the current session.
- [Symphonic article](sources/symphonic.md) — Delivery contracts, independent evidence and learning from discrepancies.

## Blueprint ingestion

- [RC3.1](sources/rc31.md) — original design and section coverage.
- [RC3.1a](sources/rc31a.md) — working revision and corrections.
- [Execution contracts](architecture/contracts.md) — scope, attempts, effects and evidence.
- [Lifecycle](architecture/lifecycle.md) — waits, cancellation and recovery.

## AWS reference blueprints

- [Ambient application](blueprints/aws-ambient.md) — baseline capabilities, signals, jobs and handovers.
- [Coding-agent hosting](blueprints/aws-coding-hosting.md) — execution, persistence, terminal and concurrency.
- [Agent-assisted SDLC](blueprints/aws-assisted-sdlc.md) — issue-driven delivery and adapter boundaries.

## Lambda reference material

- [Lambda execution options](blueprints/aws-lambda-execution-options.md) — Primary-source claim checks and comparison with the cell’s hosting, execution and orchestration contracts.

These are draft design inputs; no runtime selection or live verification is implied.
