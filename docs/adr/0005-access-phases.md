# 0005: AWS credential helper for PoC; corporate IdP for MVP

Date: 24 October 2026

Status: Accepted phased requirement; federation configuration pending

## Context and purpose

The existing AWS login does not automatically authenticate an unrelated web application. The PoC should use current team access without adding a directory.

## Decision

Use a loopback helper with the existing AWS credential chain and SigV4 for PoC. Move to corporate browser federation for MVP, retaining workspace capabilities and separate workload IAM roles.

## Alternatives considered

Direct IdP sign-in is the desired MVP experience. Cognito brokerage versus direct federation remains an implementation decision requiring the actual IdP contract.

## Consequences

The helper must validate host/origin and session/CSRF tokens, reject arbitrary targets and keep credentials outside browser JavaScript. Jobs continue after it closes.

## Verification

Credential expiry; denied principal; CSRF/origin checks; stopping helper does not stop remote work.

See [technical design](../DESIGN.md) and [agreed brief](../BRIEF.md).
