# 0009: Bound complexity and enforce one coding-quality path

Date: 24 October 2026 · Status: Accepted implementation baseline; upstream import remediation pending

## Decision

In the context of **extending an ambient application with large modules and limited execution tests**, facing **hidden branching, inconsistent tooling and difficult review**, we decided to **enforce Python complexity, branch and statement limits, cap first-party modules at 500 physical lines and provide thin Make targets for the same local/CI checks**, to achieve **cohesive changes and reproducible feedback**, accepting **upfront decomposition and explicitly measured coverage work before runtime acceptance**.

## Alternatives

A module LOC cap alone misses a complex short function. A hard function-line cap encourages artificial helpers. Copying all upstream hooks preserves conflicting tool versions. F-string prohibition harms ordinary readability; logging-specific checks address the actual interpolation concern.

## Consequences and verification

Review module cohesion at 300 lines; enforce complexity 10, branches 12 and statements 50. Prefer ordinary f-strings, structured/deferred logs and safe structured external APIs. Tests cover invalid input, boundaries and failed effects. Preserve upstream behaviour while decomposing; do not delete baseline features to pass limits. New runtime branch coverage targets 85%, but collection is not yet implemented or claimed.

**Verify:** pinned Ruff lint/format, module checker, regression tests, documentation guard and knowledge freshness. The initial Make check passes with 29 tests. Frontend lint compatibility and live service tests remain import gates.

See [adjudication](../reviews/ambient-coding-standards.md) and [coding standards](../CODING_STANDARDS.md).
