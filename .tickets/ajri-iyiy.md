---
id: ajri-iyiy
status: closed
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

**2026-11-29T12:57:21Z**

Accepted in PR https://github.com/j3brns/ambient-engg-cell-public/pull/69, merged as b14ec2b6f12303795663656f2c088196adc1ae52. Candidate 9ddd833d1e8f814292ad39a352922226d4ec9667 passed all six applicable checks and automated review. Floci verified a competing direct append is rejected and the worker saves the reply. Reservation across all writers remains open.
