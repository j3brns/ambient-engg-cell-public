# 0005: AWS credential helper for PoC; corporate IdP for MVP

Date: 24 October 2026 · Status: Accepted phased requirement; federation configuration pending

## Decision

In the context of **a PoC using the team’s existing AWS login and an MVP needing ordinary browser access**, facing **the absence of automatic authentication between an AWS console session and this application**, we decided to **use a loopback credential helper with SigV4 for the PoC, then corporate IdP browser federation for the MVP while retaining the capability model**, to achieve **start with available access and move to shared browser sign-in without redesigning authorisation**, accepting **a temporary local installation burden and a later federation integration**.

## Alternatives

Direct IdP sign-in is the desired MVP experience. Cognito brokerage versus direct federation remains an implementation decision requiring the actual IdP contract.

## Consequences and verification

The helper must validate host/origin and session/CSRF tokens, reject arbitrary targets and keep credentials outside browser JavaScript. Jobs continue after it closes.

**Verify:** Credential expiry; denied principal; CSRF/origin checks; stopping helper does not stop remote work.

See [design](../DESIGN.md) and [brief](../BRIEF.md).
