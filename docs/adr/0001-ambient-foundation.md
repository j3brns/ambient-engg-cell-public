# 0001: Derive from the AWS ambient sample

Date: 24 October 2026 · Status: Accepted for implementation; source import pending

## Decision

In the context of **a team workspace needing durable jobs and human handovers**, facing **duplicated foundation work and an upstream execution path that lacks our delivery controls**, we decided to **maintain a derivative of the pinned AWS ambient sample, reusing reviewed application components and replacing execution-critical paths**, to achieve **reach a useful engineering service sooner while retaining explicit delivery contracts**, accepting **upstream integration work, provenance obligations and ownership of the replacement execution path**.

## Alternatives

Starting from zero repeats foundation work. Adopting the sample unchanged leaves known state/retry defects. KiroCrew is reserved for a later interactive route.

## Consequences and verification

Upstream changes require review. A source import must establish reproducible checks before runtime adaptation.

**Verify:** Source provenance and licence checks; local regression suite; no deployment claim from source review.

See [design](../DESIGN.md) and [brief](../BRIEF.md).
