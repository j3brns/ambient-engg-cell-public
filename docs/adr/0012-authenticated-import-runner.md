# 0012: Import upstream history through the trusted repository runner

Date: 25 October 2026 · Status: Accepted; executed and verified

## Decision

In the context of **importing a pinned public baseline into a private repository**, facing **no authenticated shell transport and Git data connectors limited to text mutations**, we decided to **use a branch-scoped repository workflow for the history-preserving subtree import and retain a Git bundle for local continuation**, to achieve **authentic history, binary preservation and reproducible source verification**, accepting **a short-lived write-capable CI operation and explicit verification of its published head**.

## Alternatives and consequences

Copying text through the connector loses binary assets and source ancestry. Recreating local commits is acceptable only when their exact original SHA and tree match; it does not supply absent source history. The local project snapshot was verified against its authentic shallow commit; the trusted runner subsequently imported full upstream history and supplied a verified normal clone. The import runner fetches the fixed upstream SHA, checks all blobs/modes, retains notices and pushes only the named ingestion branch without force. No credentials are exported in the bundle.

The documentation guard checks project first-parent history so inherited upstream commits are not incorrectly judged against this project's root documentation rules. The import manifest remains independently inspectable. This is development tooling, not application orchestration.

**Verify:** source SHA/tree/modes, reachable ancestry, successful non-force branch publication, bundle clone identity and clean status. All application tests use mocks/emulation; no live AWS deployment is part of this execution.
