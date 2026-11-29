# ADR 0017: Bound agent-mediated surfaces and keep decisions application-owned

Date: 29 November 2026 · Status: Proposed

## Decision

In the context of **teams building early local workflows on the shared Ambient workspace**, facing **the need to adapt the interface to the work while preserving authority**, we propose **bounded agent-supplied display data with application-owned controls and revision-bound decisions**, to achieve **reuse across clarification, review and other local workflows**, accepting **a limited set of supported surfaces and application work for each new action**.

## Alternatives

Conventional forms remain the fallback and work well for fixed workflows. A general A2UI renderer could support more layouts. Its dependency acceptance and the policy for exposing additional components and actions remain open.

## Consequences and verification

The application owns the current plan, reviewer eligibility, allowed actions and recorded outcomes. Agent-supplied text can guide a reviewer. It carries no approval authority. Local workflows reuse these controls while teams decide whether demand, support or compliance warrants a separately maintained product.

The Jobs clarification spike replayed a Floci capture in Chromium. The offline plan-review harness reuses the bounded reader and form controls and checks both decisions, rejection of a stale revision, denied reviewer, and fallback against simulated plan state. See the [U02 ledger](../IMPLEMENTATION_PLAN.md#queued-a2ui-prototype).

Before live use, prove identity, a durable conditional decision on the exact plan revision, audit evidence and dispatch for the accepted version. Review the renderer dependency and catalogue separately before expanding the protocol surface.
