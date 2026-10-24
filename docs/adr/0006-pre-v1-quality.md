# 0006: Purpose-led rules and documentation enforced with code

Date: 24 October 2026

Status: Accepted; initial guard implemented

## Context and purpose

Compatibility shims and monkey patches obscure ownership before interfaces stabilise. Stale documentation misleads the next engineer even when code passes.

## Decision

Fix the owning abstraction and migrate callers through v1. Explain why each rule exists. Require substantive owning-document changes with code/config changes; inspect staged snapshots locally and each commit in CI.

## Alternatives considered

An issue alone does not authorise debt. Timestamp checks or working-tree checks permit false completion. Automated checks cannot establish semantic truth.

## Consequences

Review must assess prose accuracy and evidence scope. Hooks may be bypassed locally; protected remote checks must be configured by the repository owner.

## Verification

13 guard regression tests currently pass, including unstaged bypass, missing reference links and cross-commit documentation borrowing. Remote CI acceptance remains tied to the current head.

See [technical design](../DESIGN.md) and [agreed brief](../BRIEF.md).
