---
id: pil-lwky
status: in_progress
deps: []
links: []
created: 2026-11-29T01:36:05Z
type: task
priority: 1
assignee: codex
---
# Pilot tk for durable task provenance

Trial coordinator-assigned task history using the released tk format. Record decision context, exact tested candidate, verification and handover in Git.

## Acceptance Criteria

Verified source tag, fresh-clone ticket discovery, independent ticket edits, duplicate-claim limitation, rollback rehearsal, and PR review evidence are recorded.


## Notes

**2026-11-29T01:36:05Z**

Assignment: Codex owns this pilot. Base: e790364bb893890cae631d5c7252aea1016c11fe, tagged baseline/pre-tk-2026-11-29. Decision: the pinned upstream format and one coordinator preserve task provenance with one owner per ticket.

**2026-11-29T01:37:41Z**

Verification: candidate 7446efcbc9a0873c351f348856fa614a7a0f5e2d passed the installed pre-commit checks on WSL Linux. A fresh clone installed the checksum-pinned tk, resolved the base SHA, and found ready and blocked work. Distinct tickets merged cleanly; both clones could start the same ticket and their notes conflicted. Reverting the pilot on a disposable branch preserved an unrelated commit. PR, remote CI and maintainer acceptance are pending.
