---
id: ajri-wuyh
status: in_progress
deps: []
links: []
created: 2026-11-29T03:09:31Z
type: bug
priority: 2
assignee: codex
---
# Reject malformed Kiro terminal error evidence

Validate the documented terminal Kiro V3 runError payload before counting zero-exit output as failure evidence.

## Acceptance Criteria

Reject missing or malformed runError data and trailing records. Preserve nonzero exit and confirmed interruption precedence. Exercise synthetic cases offline.


## Notes

**2026-11-29T03:09:31Z**

Integration owner Codex. Base ff80461. Isolated candidate c2acd9703b0bfeca4898e81c3cb7d9db4b83b5fb passed eight focused cases and all applicable local hooks. Hosted acceptance remains gated by pil-qoua.
