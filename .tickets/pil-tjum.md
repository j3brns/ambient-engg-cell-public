---
id: pil-tjum
status: closed
deps: []
links: []
created: 2026-11-29T02:22:14Z
type: bug
priority: 1
assignee: codex
---
# Complete Jobs clarification capacity recovery

Follow up on merged PR #60 at b5efcb2. Preserve actionable capacity guidance across Jobs surfaces and reserve reply capacity before queue admission.

## Acceptance Criteria

Jobs retains the draft and blocks resubmission on HTTP 422. Clarification leaves room for the reply and rejects same-text input at full capacity without queue delivery.


## Notes

**2026-11-29T02:22:14Z**

Assignment: Codex owns integration. Separate writers handle the frontend and backend from b5efcb2. Acceptance requires integrated checks and protected review.

**2026-11-29T02:26:13Z**

Backend worktree passed 529 runtime tests and all applicable hooks. An independent frontend diff review confirmed the draft and submission guards. Verify the combined PR against its exact head.

**2026-11-29T02:49:54Z**

Accepted:
