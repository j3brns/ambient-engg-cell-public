# 0014: Recover known results without overwriting newer turns

Date: 25 October 2026 · Status: Accepted; mocked verification

## Decision

In the context of **SQS retries during ambient job execution**, facing **storage failures after a known agent result and late delivery of older turns**, we decided to **persist bounded per-message result checkpoints in the existing TTL table and condition conversation writes and atomic terminal publication on a fixed-size job execution owner**, to achieve **recovery without repeating a known invocation or overwriting a newer accepted turn**, accepting **additional DynamoDB writes and unresolved uncertainty before a result is durably checkpointed**.

## Alternatives and consequences

Unbounded job-level checkpoint lists and conversation deduplication sets were rejected because they eventually exhaust item size. Checkpoints expire after 17 days and reject oversized results explicitly. Conversation append and its saved marker commit together; terminal status, result, action and error fields publish in one owner-conditioned update. Superseded known checkpoints acknowledge without mutating the current job. Backend transport/storage failures return SQS partial-batch failures; business error responses remain business results.

A scheduler compares the observed due time, enabled flag and eligible status before claiming a job; pagination prevents silently ignoring later due records. Queue acceptance uncertainty remains a baseline limitation: this is no transactional outbox, invocation lease, exactly-once execution guarantee or promise of initial message ordering. Distinct turns acquire ownership by successful conditional claim. The original implementation could replay external effects after a crash before checkpoint persistence; the safety follow-up below supersedes that retry behaviour for the same queue message. Product-wide durable progression remains the separate ADR 0002 design.

**Verify:** mocked interruption → newer completion → old duplicate; saved/unsaved conversation recovery; ownership change during publication; transport/status outages; Floci conditional updates and conversation transactions. Independent review found and then verified repair of the stale-turn defect.


## Safety follow-up —25 October 2026

Before the remote call, conditionally create a separate job-invocation# marker in the existing TTL table. An existing marker without a valid result checkpoint blocks automatic reinvocation and requires explicit reconciliation. Keep known-result recovery and transactional conversation progress unchanged. This deliberately prefers a visible stopped/uncertain job over repeating an external action. Marker persistence failure prevents runtime contact; result-write/transport failure leaves the barrier in place. No lease expiry, blind marker reset or automatic replacement is introduced. Both marker/result records retain17 days, so manual redrive after that window needs explicit external-effect reconciliation. Distinct messages and standalone chat remain outside this per-message fence.

The bounded single-item conversation and execution-log guards prevent silent growth toward the DynamoDB item limit. They require explicit export/rotation for long sessions rather than pretending to implement the later paginated-store design. Signal provisioning similarly retains a disabled pending record for visible reconciliation rather than deleting evidence or declaring a failed notification successful. These changes correct execution-critical defects under the owner's maintenance instruction; no live AWS acceptance follows from them.
