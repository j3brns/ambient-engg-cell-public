---
id: ajri-wuyh
status: closed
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

**2026-11-29T12:57:21Z**

Accepted in PR https://github.com/j3brns/ambient-engg-cell-public/pull/70, merged as 23ec933da3d07ba8a1f01ef62b63d2b4631111c5. Candidate afd873be96f06075b792c10a2d8dfd82e886832a passed all six applicable checks and automated review. Eight offline Kiro evidence tests passed. Hosted acceptance remains gated.
