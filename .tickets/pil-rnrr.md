---
id: pil-rnrr
status: in_progress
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

**2026-11-29T02:09:04Z**

Assignment: Codex owns this change. Base: e52b03face8ba53fdfc253c81227c7d16c38e04d. Acceptance: full-history rejection leaves no queue send and tells the caller how to recover.

**2026-11-29T02:11:11Z**

Candidate handles DynamoDB capacity rejection before send. The offline platform suite passed 281 tests. Emulator contract and remote CI are acceptance evidence to check on the PR.
