---
id: pil-rnrr
status: open
deps: []
links: []
created: 2026-11-29T01:36:05Z
type: task
priority: 1
---
# Handle a full Jobs conversation before queue send

A full conversation may reject the human append after a versioned clarification has consumed its revision. See the implementation ledger and queue reconciliation runbook.

## Acceptance Criteria

A regression covers the full-history condition, leaves no misleading send evidence, and exposes a recoverable state without blind replay.


## Notes

**2026-11-29T01:36:05Z**

Intake: starting evidence e790364bb893890cae631d5c7252aea1016c11fe. The existing claim precedes human-turn persistence. Cover the full conversation boundary before changing any retry behavior.
