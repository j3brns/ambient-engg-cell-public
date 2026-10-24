# Agent handover

## Start here

Use [AGENTS.md](../AGENTS.md) for rules and task-specific reading; [session review](SESSION_REVIEW.md) for pending learning. This file records current state, not a second policy source.

## Current work

Publish the locally verified foundation changes and check current-head CI (F07), then import the pinned AWS ambient baseline (A01). Preserve registry, sensing/signals, S3 triggers, schedules, jobs, standalone/job chat, conversations and handovers. Kiro is an engineering extension. General jobs need no repository. Do not mistake tooling implementation for a deployed cell.

## Verification

Use uv 0.11.33 and Python 3.11.14, locked setup and make check as documented in DEVELOPMENT.md. Stage source, owning docs and generated graph together; run the staged knowledge check as well as working-tree checks. Record the current remote head's CI result, not only a historical run.

## Repository context

The source of record is the foundation/scaffold-quality branch in j3brns/ambient-engg-cell-public, reviewed in PR #3 (follow-up to merged PR #1). Issue #2 tracks the implementation ledger. This session's local repository was materialised through the authenticated GitHub connector and has no committed local ancestry; staged local checks do not establish remote history. A successor should prefer a normal authenticated clone of the review branch. Preserve any uncommitted local changes before replacing this working copy. Do not force-push, invent ancestry or treat the local unborn main as the remote main.

## Evidence limits

README diagrams were rendered and visually inspected; HTML static JSON/XML/JavaScript checks pass. A local browser launch was attempted but browser installation returned invalid archives, so full HTML browser/layout interaction is still unverified. The integrated RC3.1a removes the prepended panel. The OKF source digest tracks that working revision.
