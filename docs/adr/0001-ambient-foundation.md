# 0001: Derive from the AWS ambient sample

Date: 24 October 2026

Status: Accepted for implementation; source import pending

## Context and purpose

The team needs jobs, conversations and human handovers without rebuilding the application foundation. The sample execution path lacks required concurrency and acceptance controls.

## Decision

Maintain a derivative of a pinned AWS ambient revision. Reuse reviewed UI/API scaffolding, replace execution-critical paths, preserve provenance and licence notices.

## Alternatives considered

Starting from zero repeats foundation work. Adopting the sample unchanged leaves known state/retry defects. KiroCrew is reserved for a later interactive route.

## Consequences

Upstream changes require review. A source import must establish reproducible checks before runtime adaptation.

## Verification

Source provenance and licence checks; local regression suite; no deployment claim from source review.

See [technical design](../DESIGN.md) and [agreed brief](../BRIEF.md).
