# 0003: Separate AgentCore sessions and independent clones

Date: 24 October 2026 · Status: Accepted design; concurrency spike pending

## Decision

In the context of **concurrent assignments against the same repository**, facing **collisions in files, processes, ports and credentials**, we decided to **give each assignment a separate AgentCore session, independent clone and branch, then serialise integration into a checked feature revision**, to achieve **isolate concurrent work and produce a traceable combined change**, accepting **additional clone, dependency setup and compute cost, plus explicit integration conflicts**.

## Alternatives

Git worktrees are a useful host-local method, but do not provide process isolation and share administrative files. Kiro subagents isolate context rather than the environment.

## Consequences and verification

More clone and dependency setup costs; cache optimisation follows measurement. Dependent assignments consume an explicit integrated revision.

**Verify:** Two same-repository assignments concurrently; process loss/recovery; conflicting integration and stale publisher tests.

See [design](../DESIGN.md) and [brief](../BRIEF.md).
