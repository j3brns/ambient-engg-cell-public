# Agent handover

## Start here

Use [AGENTS.md](../AGENTS.md) for rules and task-specific reading; [session review](SESSION_REVIEW.md) for pending learning. This file records current state, not a second policy source.

## Current work

Start AMB-00 in [the ingestion plan](AMBIENT_INGESTION_PLAN.md). Ingest and reproduce the ambient baseline, contract-test with pinned Floci, then extract testable responsibilities. Kiro is a separate later feature. Use a clean branch from current main for ingestion work, per the latest owner instruction; the earlier direct-main route is superseded for this work. No source work has started. An authentic local checkout is needed for source work; container readiness gates Floci execution separately.

## Verification

Use uv 0.11.33 and Python 3.11.14, locked setup and make check as documented in DEVELOPMENT.md. Stage source, owning docs and generated graph together; run the staged knowledge check as well as working-tree checks. Record the current remote head's CI result, not only a historical run.

## Repository context

The source of record is main in j3brns/ambient-engg-cell-public; foundation PRs #1 and #3 are merged. Issue #2 tracks the implementation ledger. This session's local repository was materialised through the authenticated GitHub connector and has no committed local ancestry; staged local checks do not establish remote history. A successor should prefer a normal authenticated clone of the review branch. Preserve any uncommitted local changes before replacing this working copy. Do not force-push, invent ancestry or treat the local unborn main as the remote main.

## Evidence limits

README diagrams were rendered and inspected. RC3.1a now has Chromium layout checks at 1280, 1440, 1920 and 768 pixels across six chapters and five implementation topics, plus smoke checks for navigation, inspectors, zoom, flows, lifecycle/reset and contract examples. No page-level overflow or JavaScript errors were observed. This supersedes the earlier browser-installation blocker; it does not establish cross-browser/print accessibility or runtime deployment. See [layout review](reviews/rc31a-layout.md).
