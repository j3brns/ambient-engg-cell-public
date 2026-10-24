# 0007: Retain the baseline ambient application

Date: 24 October 2026 · Status: Accepted scope; source import and operational verification pending

Supersedes: the selective, coding-first scope of [ADR 0001](0001-ambient-foundation.md). Its provenance and execution-repair obligations remain applicable.

## Decision

In the context of **a team ambient workspace**, facing **a coding-first interpretation that omitted sensors and other baseline capabilities**, we decided to **retain the baseline AWS ambient application and add Kiro engineering as a route**, to achieve **signals, jobs, registered agents, chat and human handovers without losing their shared foundation**, accepting **the work to import, verify and maintain the complete baseline while correcting its execution defects**.

## Alternatives

A minimal coding queue would omit agreed ambient scope. Starting from zero would repeat the baseline application. Adopting unchanged would retain known execution and ownership defects.

## Consequences and verification

Retain agent registration, S3 signals, schedules, queue-backed jobs, standalone/job chat and human handovers. Sensors propose work; admission controls authority. GitLab supplies Git and delivery integration, not a mandatory issue tracker. Escalate a concrete incompatibility before removing a baseline feature.

**Verify:** import the pinned source with provenance, exercise each retained capability, then demonstrate the Kiro route alongside it. Current scaffold and source review establish neither runtime compatibility nor deployment.
