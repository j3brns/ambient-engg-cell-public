---
id: ajri-lf1b
status: closed
deps: []
links: []
created: 2026-11-29T02:55:38Z
type: feature
priority: 2
assignee: codex
---
# Download Jobs conversation history

Expose local download of the complete authorized Jobs conversation from the existing chat view.

## Acceptance Criteria

A Jobs user can download all 16 turns in order without a new service request or including the unsent draft or internal metadata.


## Notes

**2026-11-29T02:55:38Z**

Integration owner Codex. Base e60c0ec. The isolated implementation is c5927ec97c028c63185c12cb29133b5e6009d0a4. Acceptance requires the browser download contract and review of the combined candidate.

**2026-11-29T03:06:42Z**

Accepted in PR https://github.com/j3brns/ambient-engg-cell-public/pull/66, merged as 54fe1c4785bd8ffbc7b71417291105c4bf64dcbe. All six applicable checks passed on candidate 0121cf1c4d70779c3ef1e010fdfd9b781a81f6f2 at https://github.com/j3brns/ambient-engg-cell-public/pull/66/checks. Automated review completed without findings. Chromium verified all 16 turns in order, the unsent draft retained, and no additional API request.
