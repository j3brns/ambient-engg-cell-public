# 0010: Bootstrap with gh, then use glab for the GitLab PoC

Date: 24 October 2026 · Status: Accepted phased direction; application adapters not implemented

## Decision

In the context of **bootstrapping on GitHub before an on-premises GitLab PoC**, facing **different provider APIs but the same delivery responsibilities**, we decided to **use native Git for repository operations, gh for pre-PoC GitHub delivery and glab for PoC GitLab delivery behind explicit provider adapters**, to achieve **early delivery testing without embedding a host throughout the workflow**, accepting **two versioned CLI integrations and provider-specific capability tests**.

## Alternatives

Direct HTTP APIs offer finer transport control but require more initial client work. Shell commands scattered through prompts couple the harness to credentials and provider behaviour. One falsely universal CLI model would erase useful differences in reviews and pipelines.

## Consequences and verification

The provider boundary exposes explicit delivery operations, not arbitrary shell commands. Use argument arrays, JSON output, timeouts, pagination and classified failures. Inspect current destination state after uncertain mutations. Pin each CLI against the selected provider instance; choosing a CLI does not establish supported flags or equivalent semantics.

Publication credentials belong to the constrained publisher. Reading code or metadata need not grant mutation. GitLab issues remain optional intake. Keep GitHub and GitLab CI current during GitHub development.

**Verify:** provider contract tests, denied publication, pagination, malformed output, timeout, duplicate calls and successful mutation with lost acknowledgement. Live gh/glab integrations and on-premises network/authentication are pending.

See [GitLab setup](../GITLAB.md), [design](../DESIGN.md) and [coding standards](../CODING_STANDARDS.md).
