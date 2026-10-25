# Agent handover

## Start here

Use [AGENTS.md](../AGENTS.md) for rules and task-specific reading; [session review](SESSION_REVIEW.md) for pending learning. This file records current state, not a second policy source.

## Current work

The complete pinned ambient source is imported; local extraction and mocked/emulated verification are in progress. See [the ingestion plan](AMBIENT_INGESTION_PLAN.md) for gates and [the implementation ledger](IMPLEMENTATION_PLAN.md) for current evidence and blockers. Kiro remains a separate later feature. Continue on the ingestion branch with isolated writers and candidate-specific receipts. No live AWS execution is authorised.

## Verification

Use uv 0.11.33 and Python 3.11.14, locked setup and make check as documented in DEVELOPMENT.md. Stage source, owning docs and generated graph together; run the staged knowledge check as well as working-tree checks. Record the current remote head's CI result, not only a historical run.

## Repository context

The source of record is main in j3brns/ambient-engg-cell-public; foundation PRs #1 and #3 are merged and issue #2 tracks the implementation ledger. A normal clone verifies remote import commit `eecd3a80f856a176d050ae7fef56ad3fe5111d6d`. The earlier unborn-checkout blocker is resolved. Preserve uncommitted work and verify the exact candidate before publishing.

## Evidence limits

README diagrams were rendered and inspected. RC3.1a now has Chromium layout checks at 1280, 1440, 1920 and 768 pixels across six chapters and five implementation topics, plus smoke checks for navigation, inspectors, zoom, flows, lifecycle/reset and contract examples. No page-level overflow or JavaScript errors were observed. This supersedes the earlier browser-installation blocker; it does not establish cross-browser/print accessibility or runtime deployment. See [layout review](reviews/rc31a-layout.md).

## Current candidate handover

PR #5 contains the imported and decomposed source. Remote72cc86d/tree5833b2a passed GitHub Quality and mocked reproduction, with fresh independent local reproduction. Remote0958ddd/tree265d428 repairs the reviewer’s inherited version-generation finding; local lint/build, metadata and mocked browser contracts pass. Final-head CI is the remaining acceptance source; inspect PR #5 before resuming or claiming G5. All tests remain mocked/emulated. No merge, live AWS or Kiro execution is authorised by these results.
