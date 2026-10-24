# 0006: Purpose-led rules and documentation enforced with code

Date: 24 October 2026 · Status: Accepted; initial guard implemented

## Decision

In the context of **pre-v1 engineering with evolving interfaces**, facing **hidden workarounds and documentation drifting from behaviour**, we decided to **fix owning abstractions, explain rule rationale and require relevant documentation in the same commit through staged checks and per-commit CI**, to achieve **keep the design coherent and make operational guidance part of delivery**, accepting **interface migration work and review effort, since automated checks cannot prove prose accuracy**.

## Alternatives

An issue alone does not authorise debt. Timestamp checks or working-tree checks permit false completion. Automated checks cannot establish semantic truth.

## Consequences and verification

Review must assess prose accuracy and evidence scope. Hooks may be bypassed locally; protected remote checks must be configured by the repository owner.

**Verify:** 13 guard regression tests currently pass, including unstaged bypass, missing reference links and cross-commit documentation borrowing. Remote CI acceptance remains tied to the current head.

See [design](../DESIGN.md) and [brief](../BRIEF.md).
