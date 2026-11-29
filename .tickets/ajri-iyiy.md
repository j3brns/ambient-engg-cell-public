---
id: ajri-iyiy
status: in_progress
deps: []
links: []
created: 2026-11-29T03:08:35Z
type: bug
priority: 2
assignee: codex
---
# Protect Jobs reply capacity from direct append

Prevent the owner-authorized direct human append from using the final slot while a claimed Jobs turn awaits a reply.

## Acceptance Criteria

At the boundary, a competing human append returns 409 and the Jobs worker still stores its reply. The scope is the direct endpoint.


## Notes

**2026-11-29T03:08:35Z**

Integration owner Codex. Base ff80461. Isolated candidate ca7b1adeaf739cf5dfc2390a091c50b00722e320 passed all applicable local hooks. Verify the ordered append and worker reply in Floci on the integrated PR.
