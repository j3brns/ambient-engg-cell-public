# Ambient Engineering Cell: technical design

The offline plan approval write records an inert dispatch intent atomically with the approval receipt. Both carry the exact plan ID, revision and digest. Request changes creates no intent. A separate offline consumer checks the current plan and both records against that intent. One DynamoDB transaction creates a pending work record keyed by the plan ID, revision and digest and adds its consumption receipt to the plan. It preserves the intent and approval for audit. Conditional conflicts leave existing records intact, and ambiguous errors propagate for reconciliation. A future execution handoff must verify the digest against canonical executable artifact bytes and establish approved routing, execution and recovery.

[ADR 0017](adr/0017-bounded-agent-mediated-surfaces.md) records the proposed boundary. The offline plan-review feasibility harness reuses the bounded surface envelope parser and the Jobs form controls. An agent can supply bounded display text. The plan summary comes from the application record. The form owns the two decision actions and uses the revision from the application record. A simulated decision endpoint owns reviewer eligibility and the current revision. The harness is a Vite development entry backed by simulated state.

A separate offline persistence spike uses one conditional DynamoDB update on an application-seeded plan. The lookup key is the plan ID. The write requires the stored revision, content digest and eligible reviewer to match and the decision receipt to be absent. It stores the decision, exact plan identity, reviewer identity and server-generated timestamp together. The adapter expects the caller to supply a verified principal and returns the same rejection for missing, stale, denied and already-decided records. The Floci fixture supplies that principal and uses an isolated test table. A production identity binding, reviewer policy, route and exact-version dispatch remain open.

An interrupted runtime reply may supply two clarification messages within a 4096-character ASCII JSON encoding. The worker checkpoints the optional surface and publishes it with the interrupted job under the execution owner condition. A versioned claim consumes it. The opt-in detail form reads the surface only on the interrupted revision and validates the fixed component graph and action binding and uses the existing revision-bound submission API.

Version 0.1 · Initial design 24 October 2026

This document covers the maintained application and the proposed engineering extension. An earlier sandbox deployment passed authenticated read-only smoke checks. See the [implementation ledger](IMPLEMENTATION_PLAN.md#current-position) for evidence and current acceptance gates.

## 1. Architecture decision: derive, do not rebuild from zero

**Decision: retain the baseline AWS ambient application in this repository, correct execution-critical defects, then extend it with the Kiro engineering route.**

The retained baseline includes the React frontend, agent registry, S3 signals, scheduled jobs, queued execution, job views, standalone chat, per-job chat, conversations and human handovers. DynamoDB, SQS and deployment scaffolding support these capabilities. Import and verify that baseline before adding the engineering route; source review is not deployment evidence.

It does not supply the required Kiro adapter, dependency scheduling, concurrent feature integration, protected GitLab acceptance or reliable attempt fencing.

| Approach | Assessment |
| --- | --- |
| Start from zero | Clean boundaries, but repeats UI, API and infrastructure work before proving Kiro integration. |
| Adopt the sample unchanged | Fast demonstration, but incorrect for concurrent code mutation and the agreed delivery contract. |
| Maintained derivative | Selected: retain the baseline ambient application, repair execution boundaries and add engineering capabilities. |

Because this destination already exists, it need not be a GitHub-native fork. At source-import time, preserve the pinned upstream history through an explicit import/merge strategy, retain MIT-0 notices, and record the source commit in an UPSTREAM document. Do not automatically mirror upstream changes into the working branch. Review updates and run regression checks before adoption.

PR #5 merged the pinned import and locally reproduced baseline. The original-code licence remains an owner decision; upstream notices remain applicable.

## 2. Evidence and provenance

Upstream inspected: [sample-ambient-agent](https://github.com/aws-samples/sample-ambient-agent), commit [7b9e0f1](https://github.com/aws-samples/sample-ambient-agent/tree/7b9e0f1b7d45ac4c704e6f40090d029323e43c79).

Source inspection identified:

| Component | Finding | Required treatment |
| --- | --- | --- |
| job_execution/worker.py | Reads a job, then sets busy without a conditional attempt claim | Replace with conditional dispatch and attempt ownership |
| job_execution/worker.py | Catches execution exceptions and returns an error value ignored by the SQS caller | Classify errors explicitly; propagate retryable delivery failures |
| job_execution/status.py | Status writes have no expected state/version; failures are logged and swallowed | Conditional state transitions; failed durable writes must not acknowledge success |
| job_execution/api.py | Deduplication uses job plus trace ID, with no deduplication when trace ID is absent | Client action keys and domain-level run identity |
| Infrastructure | Synchronous worker timeout is 15 minutes; queue visibility is also 15 minutes | Short dispatch path and asynchronous completion; derive queue settings from actual worker behaviour |
| frontend/src/pages/jobs.tsx | Status tabs and tables | Add board projection; preserve useful job chat |
| Agent | LangGraph-based agent with explicit human-input termination | Retain the baseline route; add a supervised Kiro coding route |
| Ownership | User-owned resources | Add team membership and capability checks |
| Completion | Agent completed maps directly to job completed | Add route-specific validation; engineering adds integration, CI and review |

These are static findings, not reproduced production incidents. Source comments and threat-model assertions are not substitutes for tests.

## 3. Components and ownership

The [maintained baseline and Jobs diagram](#maintained-jobs-request-and-clarification) describe the current application. The table below describes the proposed engineering architecture, including the baseline services it extends.

| Component | Responsibility |
| --- | --- |
| Workspace UI | Retained agents, signals, schedules, jobs and chat; engineering Kanban, plans, evidence and approvals |
| Agent registry | Versioned registered-agent routes, owners, capabilities and execution configuration |
| Sensors/source adapters | Observe S3 uploads and schedules initially; repository/pipeline/board events through later adapters |
| Signal service | Filter, correlate and deduplicate observations, then propose a job or continuation without granting authority |
| Conversation service | Standalone and job-scoped chat, preserved context and human handovers |
| Access adapter | PoC SigV4 path; later corporate browser authentication |
| Step Functions Standard | Durable stage progression, dependencies, retries and waits |
| Job service | Versioned records, run generations, approvals, claims and admission checks |
| DynamoDB | Versioned jobs, assignments, attempts, decisions and delivery outbox |
| Outbox dispatcher and SQS | Recoverable delivery of eligible assignments |
| Runtime adapter | Starts and monitors a bounded Kiro execution in AgentCore |
| Kiro worker | Plans, edits, invokes permitted development tools and proposes outcomes |
| Integration worker | Combines accepted child revisions in a dedicated integration checkout |
| Publisher | Publishes approved candidate revisions and draft MRs using scoped credentials |
| GitLab adapter | Reads authoritative pipeline/MR status and records exact-revision evidence |
| Artefact store | Versioned plans, patches, manifests, logs and browser evidence |
| Reconciler | Finds expired attempts, undelivered outbox entries and uncertain external outcomes |
| Notification adapter | SES initially; Teams later |

RC3.1a selects Step Functions Standard for durable progression. DynamoDB owns versioned records and claims; SQS buffers dispatch. This retains the blueprint process owner and avoids constructing a separate durable orchestration engine.

### Maintained baseline boundaries — phase R

The maintained application uses the following layout. The implementation ledger records candidate-specific verification.

| Location | Ownership and dependency direction |
| --- | --- |
| `src/ambient_cell/domain/` | Pure validation, state and envelope decisions; no AWS SDK, framework or environment access |
| `src/ambient_cell/platform/` | AWS service adapters, handlers and job orchestration with injected collaborators; depends on domain, not the baseline agent implementation |
| `src/ambient_cell/agent/` | Baseline framework agent, tools and turn control; depends on domain contracts, not platform handlers |
| `frontend/` | Retained React jobs, registry, signals and chat surfaces |
| `infrastructure/` | CDK composition and deployable packaging; verifies handler/assets without changing resource identities silently |
| `agent/` | Agent deployment assets and configuration; imports installed application code rather than duplicating it |
| `checks/{platform,agent,infrastructure}/` | Application characterisation, boundary, contract and packaging checks |
| `tests/` | Contributor tooling tests |

Composition roots create real AWS clients and inject service dependencies. Tests supply controlled collaborators; production does not select test doubles or import by rewriting paths. Avoid parallel old/new runtime trees and compatibility shims. Preserve the pinned original through Git history and notices; maintained code is the single runtime implementation. Installed-wheel and staged deployment checks must run outside the checkout so source-tree imports cannot conceal missing packages or assets.

This is a structural baseline change. Step Functions, Kiro supervision, team approvals and engineering delivery below remain proposed target contracts. Phase R does not implement a new orchestration engine or adopt Symphonic's runtime.

### Maintained Jobs request and clarification

![An authenticated Jobs request crosses the API ownership check, enters SQS, and runs in an AgentCore Runtime. DynamoDB stores job status, conversation history and execution checkpoints. An interrupted job returns a question to its owner and re-enters the queue path after a versioned response.](img/ambient-system.svg)

[Open the full-size diagram](img/ambient-system.svg) or [edit the Draw.io source](img/ambient-system.drawio).

The API verifies the Cognito caller owns the job. The worker uses its IAM role to invoke the registered AgentCore Runtime and stores results against the queue message identity. When the runtime asks a question, the worker saves the conversation turn and publishes the interrupted job. The owner's response must claim the exact pending job revision before it can append the human turn and enqueue a continuation. If the conversation is full, the request stops before sending. The [uncertain delivery procedure](RUNBOOK.md#jobs-clarification-with-uncertain-queue-delivery) owns recovery.

The intended operating model keeps runtime, admission and evidence services shared while early workflow solutions are owned by the teams closest to the problem. Repeated demand and sustained support, compliance or lifecycle obligations can justify giving a capability its own product owner. These are design boundaries for ownership. Cross-team tenancy has yet to be validated.

## 4. Records and invariants

Offline plan work materialization verifies SHA-256 over the exact artifact bytes against the approved digest before creating work. The offline schema is a single UTF-8 JSON object with one `steps` field, 1–16 nonblank text steps, 512 UTF-8 bytes per step and a 12 KiB artifact cap. Duplicate and unknown fields are rejected. The execution route must verify the bytes it uses and apply route-specific policy.

Use stable IDs and conditional version updates. Large content is stored by reference and digest.

| Record | Minimum content |
| --- | --- |
| Job/card | workspace, source reference, repository, mode, scope, state/version, parent, budget, accepted plan |
| Assignment | job, role, dependencies, base SHA, allowed scope, config digest, acceptance profile |
| Attempt | assignment, monotonically increasing generation, runtime/session references, lease, deadline, outcome |
| Plan | immutable version, tasks, dependencies, acceptance criteria, scope and budget proposal |
| Decision | request ID/version, plan or action digest, actor, entitlement, decision, expiry |
| Evidence | writer, source SHA, profile/version, toolchain, outcome, artefact references |
| Publication | action ID, target project/ref, expected old SHA, candidate SHA, destination receipt |
| Outbox | event ID, target operation, payload reference, delivery state |
| External mapping | source system/item, source version, job ID, explicit rerun generation |

Invariants:

1. Only one active attempt generation owns an assignment.
2. An expired attempt cannot advance state or publish.
3. Child concurrency consumes a shared parent/team budget.
4. Completion receipts never come solely from model-written text.
5. Approval applies only to its immutable proposal and current authority.
6. Independent children may run concurrently; shared integration writes are serialised.
7. Review or dependency waits do not require live compute.
8. An uncertain side effect is reconciled before retry.
9. Mandatory acceptance checks cannot be removed by the candidate change.
10. IAM and destination credentials must enforce these boundaries, including shell bypass paths.

## 5. Queueing, dispatch and recovery

A user action or accepted signal carries a stable request ID. The job service validates role, repository admission, mode, guidance and budget, then transactionally updates the record and writes an outbox entry. Dispatch delivery may repeat; admission must not.

Every SQS envelope identifies an immutable dispatch ID, run generation and expected assignment version. The consumer rejects obsolete deliveries even if the card has since become eligible again. It conditionally claims that exact dispatch and increments its attempt generation. It persists the claim before starting compute. Dispatch/start ambiguity is reconciled using stored runtime and launch correlation. Do not assume AgentCore start APIs provide idempotency without verifying the selected API.

Use a short-lived dispatcher. Long Kiro runs report execution observations through a runtime supervisor to an external completion service, rather than holding the sample Lambda open for the entire coding turn. Validate the actual asynchronous AgentCore mechanism during the first spike.

If that mechanism does not support the intended contract, stop at the feasibility gate and select a supported invocation design. Do not conceal the limitation with an unverified process daemon.

Admission atomically reserves team concurrency and a parent budget allowance; completion and reconciliation release or settle reservations. Cost limits are estimates until the Kiro metering and stop mechanism is proven. Hard time, tool and attempt limits apply regardless.

Heartbeats renew leases within a fixed deadline. Cancellation denies new publication authorisations, requests process termination and fences late results. It cannot undo a publication already in flight; record that outcome as uncertain and reconcile the destination before declaring cancellation complete. Expired leases do not authorise blindly starting a replacement that can still publish alongside the old worker.

The reconciler repairs stuck dispatch, checks unknown publication outcomes and exposes actionable failure states. Retryable infrastructure failure differs from failed acceptance and from cancelled work. Numerical retry/deadline settings are configuration decisions still to agree.

### Sensors and signal admission

Retain the baseline S3-upload and scheduled-job paths. A sensor records the source identity, event/occurrence identity, observation time and relevant source version. Signal configuration identifies the registered agent route, matching criteria, owner and execution policy. Filter, deduplicate and correlate before job admission. Replayed events return the recorded admission outcome; schedules use an occurrence identity so missed-run policy is explicit.

An observation may create a pending job, queue a job under standing policy, or attach evidence to an existing job. Admission rechecks scope, authority, capacity and budget. Preserve review-first and authorised automatic execution as explicit choices; a sensor never confers authority. Changes to a source or policy cannot silently rewrite accepted job inputs.

Repository and pipeline sensors are later adapters, not substitutes for baseline S3 and scheduled signals. GitLab source-control operations use Git; its API supplies merge requests and CI evidence. GitLab Issues remains optional. Shared upload matching must enforce the intended team scope rather than inherit undocumented cross-user behaviour.

Retain standalone chat as a conversational route and job chat as a continuation interface. Neither can bypass validated job admission, approvals or route-specific acceptance. General ambient jobs do not require a repository, feature branch or MR.

## 6. Planning and concurrent implementation

Ready(plan-only) queues planning. Its immutable output enters plan review. Approval validates scope, digest, reviewer entitlement and current job version, then creates/adopts assignments and queues eligible children.

Ready(plan-and-execute) authorises bounded planning and implementation under standing policy. Deterministic validation still checks the proposed task graph, cycle freedom, repository scope and aggregate budget. Scope expansion requires approval.

Every child gets its own branch, independent clone and AgentCore Runtime session at a recorded base. Concurrent same-repository assignments are supported by separate execution environments. Git worktrees remain an alternative within one trusted host; they are not the selected isolation mechanism and are not a user requirement. The integration worker also has its own checkout and exclusive publication generation.

Dependency semantics must be explicit: a child requiring another child's code consumes a named integrated revision containing that output, not merely the other child's status label.

## 7. Integration and acceptance

1. Accept child artefacts only from current attempts.
2. A dedicated integration assignment combines immutable child commits in deterministic dependency order.
3. Resolve mechanical conflicts within scope; escalate semantic conflicts or exhausted repair limits.
4. Publish the combined candidate to an allowed feature branch through the publisher.
5. Run GitLab acceptance checks against the recorded candidate SHA.
6. Collect independent receipts and prepare/update one draft MR for the feature in that repository.
7. Enter change review. Human feedback can authorise bounded repair.
8. Revalidate after any candidate change or target-branch movement according to the acceptance profile.
9. Observe authoritative GitLab merge status before applying the provisional Done convention.

Unrelated cards have separate branches/MRs. Integration must not overwrite another feature's refs. The publisher checks the current integration generation and lock ownership as well as the expected remote SHA; a stale integration process cannot publish after its lease expires. Use expected-reference checks and reconcile lost acknowledgements by inspecting the remote before repeating publication.

GitLab runner/check configuration is protected separately from candidate code. Candidate tests can supplement mandatory tests. Neither local browser checks nor a second model's review is independent acceptance by itself.

## 8. Kiro worker and tools

Package pinned Kiro CLI, language toolchains, Git and optional browser dependencies. Resolve configuration before launch; exclude developer-global settings. Record versions and startup checks.

The adapter translates native Kiro events into the application protocol. Required tool startup failures must fail the assignment. A model-generated completed string cannot substitute for supervisor-observed process state and validated artefacts. A supervisor sharing the coding worker's security context is not inherently trusted: treat its reports as execution observations, never independent acceptance. Keep authoritative state transitions and publication credentials outside the coding VM, and prove the worker cannot alter the launcher configuration or obtain completion credentials that would bypass active-attempt checks.

The feasibility spike must prove the pinned Kiro CLI/profile can create and resume the intended versioned plan/task breakdown in hosted operation, including plan-only interruption and approval continuation. Desktop planning capability is not assumed to imply headless parity.

A human-question tool persists the request through a trusted channel and causes supported loop termination/pause. A pending string alone is insufficient. A response wakes a new bounded attempt with the correct context; stale requests are rejected.

Kiro authentication and approved headless entitlement require verification. The Runtime execution role is not assumed to supply Kiro model access. Publication credentials and workflow callback secrets must not be placed in the coding shell.

Browser tools are enabled for relevant cards, using task-scoped profiles and test credentials. Store screenshots, scenario details and tested SHA. Human application-preview routing is a separate optional feature.

## 9. Identity and network

PoC: a loopback-only local helper serves/proxies the UI and signs backend requests with temporary credentials from the existing AWS profile. No static AWS keys or credentials are exposed to browser JavaScript. Validate origins, host headers and per-launch session/CSRF tokens; reject arbitrary proxy targets. Use the installed AWS credential provider chain and surface expiry clearly.

The backend maps verified IAM principals to team capabilities. Never accept actor or role claims from untrusted request bodies. Proposed capabilities include view, submit, answer, approve, cancel and administer; exact role mappings remain open.

MVP: corporate IdP browser sign-in replaces the helper. Decide direct federation or Cognito brokerage once the IdP contract is known. Preserve stable actor audit identity and the same capability model.

Workloads use distinct IAM roles. The coding worker cannot assume the publisher's role. GitLab merge/deployment permissions remain separate from workspace approval.

Prove on-premises GitLab routing, DNS, TLS trust and least-privilege repository access. Include package registries, Kiro endpoints and required AWS endpoints in egress validation. A working internal poller does not prove the remote worker has these routes.

## 10. UI and communications

Versioned Jobs clarification text must encode as valid UTF-8 and fit the conversation message byte limit. The API returns HTTP 400 for invalid or oversized text before the revision claim, leaving the pending clarification available for correction.

An explicit Jobs clarification can include `expectedHandoverRevision`, the `updatedAt` value of the interrupted job shown to the user. The execute endpoint requires response text and conditionally moves the exact owned, interrupted, action-required revision to busy before persisting the human turn or sending the queue message. The conditional write returns the claimed revision's session and agent identifiers for the human turn. A mismatch returns HTTP 409 and the client can refresh the job. Calls without the revision retain existing execution and job-chat semantics. This admission check covers competing submissions for the revision. An uncertain send still requires reconciliation because job admission and queue delivery are separate writes.

The claim writes the latest `handoverDelivery` receipt on the job atomically with admission. It contains the consumed revision, admission ID, phase, recording time, and the SQS `messageId` when acknowledged. The receipt can appear in the owning user's job data and carries no response text, trace header or exception details. The API records `sending` before calling SQS and `acknowledged` only after receiving a message ID. A failed or superseded acknowledgement write preserves the accepted HTTP 202 response and logs the job and acknowledged message IDs when available. Receipt updates require the matching owner, admission ID and previous phase and leave worker-owned fields intact. A consistent read of `claimed` after the request has ended means this admission had yet to reach the send step, though the human turn may already have been stored. `sending` without an acknowledgement or worker observation leaves delivery unresolved. The latest receipt is not a history of admissions. Worker state may belong to another attempt and cannot establish delivery for this revision by itself.

A claimed clarification appends its own human turn even if its text matches an earlier turn. The bounded write requires space for the human turn and the worker reply. If the bounded human-turn write rejects a conversation without that space, the API conditionally transitions the same busy, claimed admission to error and returns HTTP 422 with session-rotation guidance. The claimed receipt stays intact for reconciliation. Other storage errors propagate through the existing failure path.

Worker support for integer `handoverFenceVersion: 1` binds the current admission to one physical SQS message ID. The producer emits no fence marker. A message without a marker retains existing behavior. For a marked message, the conditional execution-owner write checks the admission, binding and busy job snapshot before creating an invocation marker. A different physical ID or obsolete receipt cannot bind. Storage failures and owner-claim races leave the delivery retryable. Saved results recover through the same physical message ID. The marked conversation transaction checks current ownership, admission and binding while appending the turn and marking checkpoint progress. It also initializes a missing conversation within that transaction. Final job publication checks ownership, admission and binding independently, including when the conversation was already saved. A cancelled conversation transaction leaves the delivery retryable. A publication condition miss treats the result as superseded.

On a clarification conflict, the Jobs list and detail dialogs retain the editable draft and disable submission for the open revision. The dialog tells the user to copy the draft before closing to review the latest job. The client refreshes the job queries without rebinding the draft. Inline Jobs chat also retains the draft and blocks sending after a conflict. It marks the job query stale without replacing the open chat, and tells the user to copy the draft and reopen the job to review the latest state. Opening a clarification explicitly starts a new draft for the revision the user chooses to review.

A full-conversation clarification response (HTTP 422) also leaves the draft editable while blocking submission in both Jobs dialogs and inline chat. The client preserves the capacity outcome by skipping automatic retry and displays guidance to copy the draft, export the history and start a new session. The Jobs Chat header downloads the complete loaded history as JSON from the authorized conversation response, without including the draft or sending a new request.

Versioned queue messages carry the claim's opaque `handoverAdmissionId`. The worker records its first observed SQS message ID and time only if the job still has that admission's receipt. Sender acknowledgement updates its own receipt fields and preserves that observation. An observation confirms the worker received a message for the admission and does not establish execution success. The worker still uses the SQS message ID for execution ownership and recovery.

The local A2UI clarification prototype maps one v0.9.1 surface to the existing Jobs detail controls. The accepted component graph binds one text field to `/response` and one submit action to the existing `humanResponse` request. Job selection, authentication, and submission stay application-owned. Invalid fixtures fall back to the standard clarification form. A build-time switch keeps this fixture path out of standard builds. Live agent-supplied surfaces require a separate server-side handover contract.

Board columns project lifecycle states; they are not the execution lock. Cards display parent/dependency links, repository, mode, stage, pending question, evidence and MR.

Plan approval queues implementation automatically. Change review is distinct from plan review. Answers do not expand authority. Conflicting writes return a version conflict and refresh the view.

SES sends notifications for pending input, exhausted repairs and review availability. Record delivery independently, retry with deduplication and never block job progression on notification failure. Verify SES sender/region before enabling. A PoC workspace link requires the local helper.

MVP Teams interaction uses authenticated responses mapped to workspace entitlement and exact pending-request versions. Notification transport never becomes the authoritative approval store.

Native terminal attachment is lower priority. Retain runtime/session/shell references where applicable. A new shell is not automatically the existing headless Kiro process. Recovery from replaced compute restores artefacts and context, not a live PTY. Inspection must not interfere with active work. A human editing takeover pauses automated writers through the job service, records the resulting revision and invalidates affected acceptance evidence before automation resumes.

### Board state projection

Jobs detail shows the latest clarification delivery receipt when it has a recognised phase, a revision and a valid recorded timestamp. The read-only panel labels the queue acknowledgement and worker observation separately and displays their available identifiers and UTC timestamps. The job status remains the source for the execution outcome. The panel exposes no clarification text or recovery action.

| State | Entry and exit |
| --- | --- |
| Backlog | Editable intent; Ready requests admission under the selected mode |
| Ready / queued | Readiness validated, waiting for capacity or eligible dependencies |
| Running | Active planning, implementation, integration or verification attempt |
| Awaiting input | Versioned question persisted; valid answer queues continuation |
| Plan review | Plan-only output; authorised approval queues implementation |
| Change review | MR and evidence available; feedback queues bounded repair |
| Blocked / failed | Dependency, exhausted budget or execution failure; explicit recovery required |
| Integrated | Child incorporated into a recorded parent revision |
| Done | Provisional: required MR merge confirmed by GitLab |
| Closed | Declined/cancelled with known effect status; unknown effects remain reconciling |

Execution substates and retry timers are not exposed as editable board locks. State changes are validated commands, not unrestricted drag-and-drop updates.

## 11. Implementation backlog and exit gates

| Phase | Deliverable | Exit evidence |
| --- | --- | --- |
| 0: Baseline | Pinned full ambient import, provenance and retained-capability verification | Agent registry, S3 signal, schedule, queue, jobs, standalone/job chat and human handovers exercised; licences retained |
| R: Maintained baseline | Installed package, injected platform orchestration, pure domain and separate agent boundary | Phase R gates in the ingestion plan; exact-candidate CI and independent reproduction |
| 1: Feasibility | Kiro on AgentCore, GitLab access, isolated concurrent runs, browser dependency check | Two same-repository assignments run concurrently; disconnect does not end work; artefact recovery demonstrated |
| 2: Job core | Claims, outbox, attempt fencing, completion and reconciliation | Duplicate delivery runs once; failed durable write is not acknowledged; expired worker cannot publish |
| 3: Team PoC UI | Native cards, two Ready modes, plans, child graph, local helper | Authorised plan approval queues children; denied role cannot approve; CSRF/origin rejection tested |
| 4: Delivery | Publisher, integration, protected CI, draft MR, repair | Combined SHA checked; conflict repair bounded; lost push acknowledgement reconciled |
| 5: PoC operation | SES, evidence retention, limits and operator controls | Waiting consumes no worker; cancellation fences effects; budget exhaustion escalates |
| 6: MVP | IdP, Teams, operational hardening | Identity mapping, stale approvals, membership revocation and recovery exercised |

Retain the baseline ambient capabilities in the PoC scope. Source import does not prove operation: record each capability as imported, locally checked or remotely verified. Any concrete incompatibility that would remove a baseline capability requires a documented escalation. Engineering features extend these routes rather than replace them.

## 12. Verification matrix

| Scenario | Required result |
| --- | --- |
| Same S3 event delivered twice | One admitted job or recorded duplicate outcome |
| Replayed scheduled occurrence | No duplicate execution; missed-run policy visible |
| Signal matches without current authority | Pending/rejected admission; no unauthorised execution |
| Registered general agent job | Runs without an engineering repository or MR requirement |
| Standalone and job chat | Context preserved; job responses follow current request/version checks |
| Two consumers receive the same assignment | One active claim; duplicate acknowledged without a second execution |
| Two independent cards target one repository | Both run concurrently in isolated environments |
| Child dependency not satisfied | Dependent child cannot start |
| Child completion arrives from an old attempt | Rejected; state and feature branch unchanged |
| Process dies after writing artefacts | New attempt restores known inputs/outputs; unfinished work remains visible |
| Job state persisted but dispatch fails | Outbox retries without duplicating the job |
| Runtime starts but acknowledgement is lost | Reconcile before launching another writable attempt |
| Human answers an obsolete question | Response rejected or retained as non-authoritative history |
| Plan changes after approval | Old approval cannot authorise the changed plan |
| GitLab push succeeds but receipt is lost | Inspect target ref; do not blindly repeat the mutation |
| Candidate changes after CI | Previous evidence cannot accept the new SHA |
| Target branch moves before merge | Revalidate the integration according to protected policy |
| Kiro edits skills/check files | Changes remain proposals; current governing snapshot/checks remain protected |
| Browser finds regression | Bounded repair followed by fresh checks |
| Email fails | Job remains actionable in the workspace |
| Local helper stops | Remote work continues |
| Stale delivery after a new retry generation | Old dispatch cannot claim the later generation |
| Cancellation races with successful push | Destination reconciled; accepted effect recorded |
| Expired integration worker attempts publication | Generation/ref checks reject it |
| Children compete for the last capacity allowance | Atomic reservation admits only permitted work |
| Parent budget exhausted across children | No new dispatch; defined policy pauses/stops active work |
| MR closed without merge | Card is not marked Done |

These are required future tests. None has been executed against a deployed cell.

## 13. RC3.1 alignment and intentional changes

Retain durable work, explicit handovers, pinned configuration, independent evidence and the protected merge/deployment boundary.

Change the worked example from Jira-specific intake to a generic Kanban source. Replace the initial sequential pilot assumption with concurrent child execution and serialised integration. Add the agreed team scope, PoC AWS-login helper, later IdP access and notification phases.

RC3.1a retains Step Functions Standard as the process owner. The job service, dispatch and recovery contracts must pass the verification matrix.

## 14. References

- [AWS ambient source](https://github.com/aws-samples/sample-ambient-agent/tree/7b9e0f1b7d45ac4c704e6f40090d029323e43c79)
- [Worker implementation reviewed](https://github.com/aws-samples/sample-ambient-agent/blob/7b9e0f1b7d45ac4c704e6f40090d029323e43c79/backend/functions/multi_agent/job_execution/worker.py)
- [Status implementation reviewed](https://github.com/aws-samples/sample-ambient-agent/blob/7b9e0f1b7d45ac4c704e6f40090d029323e43c79/backend/functions/multi_agent/job_execution/status.py)
- [AWS ambient pattern article](https://aws.amazon.com/blogs/machine-learning/building-ambient-agents-with-amazon-bedrock-agentcore-from-event-driven-signals-to-human-in-the-loop-workflows/)
- [AWS coding-agent hosting article](https://aws.amazon.com/blogs/machine-learning/its-safe-to-close-your-laptop-now-hosting-coding-agents-on-amazon-bedrock-agentcore/)
- Supplied source identities, coverage and claim limits: [maintained-source reconciliation](reviews/maintained-source-reconciliation.md).

## RC3.1a decision update

Separate AgentCore sessions with independent clones are selected for concurrent execution. Worktrees are an alternative method, not a user preference or requirement. Step Functions Standard owns durable progression. Optional later KiroCrew hosting must preserve the job and acceptance contracts. See [RC3.1a HTML](ambient-engineering-blueprint-rc-3-1a.html) for the illustrated revision summary.

## Kiro orchestration boundary

Kiro supports its own sub-agent and workflow coordination. Use it for bounded reasoning and delegated analysis inside an assignment; sub-agents share the workspace and do not create the selected cross-assignment isolation boundary. Step Functions owns team jobs, child-card admission, durable approvals and integration. Do not duplicate the same dependency graph in competing schedulers. A native workflow must return a stage outcome rather than independently publishing or completing the parent job.

Plan-only means the implementation capability remains denied until a recorded approval authorises the accepted plan. Headless permissions or trust-all settings must not auto-answer that platform approval. The exact launch, pause and continuation mechanism must be proven with the pinned Kiro CLI before deployment.

Primary references: [Kiro sub-agents](https://kiro.dev/docs/cli/chat/subagents/), [Kiro Workflows](https://kiro.dev/docs/workflows/), [headless execution](https://kiro.dev/docs/cli/headless/).

## Decision history

The [ADR index](adr/README.md) records selected architecture methods and verification gates. Update the design and supersede the relevant ADR when a method changes.

## Baseline scope correction

[ADR 0007](adr/0007-baseline-ambient.md) supersedes the selective, coding-first scope of ADR 0001. The full baseline ambient application is the starting point; Kiro engineering is an added route. Historical decisions remain available to explain the correction.

## Git provider bootstrap sequence

Use native Git for clone, fetch, branch, commit and push. The pre-PoC GitHub delivery adapter uses gh; the PoC on-premises GitLab delivery adapter uses glab. Provider-specific commands remain behind explicit operations; constrained publication owns mutation credentials. These application adapters are planned, not implemented by the CI scaffold. See [ADR 0010](adr/0010-git-provider-cli.md).

## Baseline reproduction and extraction

[ADR 0011](adr/0011-reproduce-before-extracting.md) selects pinned baseline reproduction, Floci integration contracts and incremental extraction before Kiro as a separate feature. [The execution plan](AMBIENT_INGESTION_PLAN.md) owns engineering packages and go/no-go gates; these do not implement the application scheduler.

## Maintained example tool

The example `inspect_text` accepts supplied text up to65536 Unicode characters and returns bounded JSON metadata: character/UTF-8 byte/whitespace-word/line counts and SHA-256. Empty input has zero lines and a trailing newline adds no line. Invalid types, invalid Unicode and excessive input return explicit errors. It performs no expression evaluation, file access or network activity. A digest identifies exact bytes; it is not authenticity or authorisation evidence. The calculator and its SimpleEval dependency are retired by owner instruction; callers must select `text_inspection`, with no legacy alias.


## Maintained runtime safety follow-up

Signal HTTP controls validate JSON objects, bounded text/configuration and real booleans; strings such as "false" never grant automatic execution. Signal listing traverses DynamoDB pages and propagates storage outages. S3 signal creation first persists a disabled pending record with desiredEnabled; only successful notification configuration permits activation. Failed provisioning returns503 with the durable signalId for explicit reconciliation. Enabling/changing a trigger and deletion disable admission before external effects. Notification errors propagate instead of reporting success. Matching rereads candidate records consistently because the GSI may still contain the previous enabled state. This is a reconcilable state transition, not a transactional outbox or a guarantee against every concurrent notification edit.

Before queued agent execution, a conditional per-message invocation marker is written in the existing idempotency table. Only its creator may contact the runtime. A retry first reuses a known result checkpoint; without a result, an existing marker blocks another invocation and publishes an actionable error while the message proceeds towards its DLQ. Unknown marker-write outcomes also stop invocation. An operator must inspect external effects before admitting a deliberate new attempt. This fences automatic retries for one message within the17-day retention window; it does not deduplicate distinct message IDs, implement an invocation lease or promise exactly-once external effects. Standalone chat retains its separate async execution contract and is not covered by this queue-message fence.

The current single-item conversation format is bounded to 16 messages, each at most16384 UTF-8 bytes, with bounded metadata and an atomic count condition on every append writer. No text is silently truncated. Standalone-chat human writes and the direct conversation API's human append leave one slot for a reply. This prevents that API from consuming the last slot while a Jobs clarification is queued and does not establish a durable reservation across all writers. A full-session error is retained in standalone thread status without retrying the runtime merely to append another error. Direct chat/conversation API capacity errors are409 and require export/new-session rotation. Legacy oversized records are not migrated automatically. Job result checkpoints survive downstream conversation-capacity failures so retries do not reinvoke known work. A separate-record/paginated message store remains the appropriate future design for long sessions; this change supplies a safety bound rather than claiming that migration is complete.

Execution-log entries are capped at1024 UTF-8 bytes and100 entries per job. Capacity rejection emits a warning/metric; unrelated DynamoDB validation/storage errors propagate. Platform handlers attach the Lambda request ID. Queue bodies, full request events, signed CloudFormation response data, S3 object paths and untrusted exception text are removed from the changed diagnostic sites; logs retain operation, location, relevant IDs and error class. No blanket sensitive-data or third-party telemetry certification is implied.

CDK creates actionable SNS-backed alarms when monitoring is enabled: nine application functions each have error, throttle and log-derived error alarms; the job queue has an oldest-message alarm and both DLQs have visible-message alarms. Log-derived errors cover handled HTTP500 and partial-batch errors that Lambda Errors alone misses. Delivery still requires the configured SNS recipient to confirm its subscription and a live alarm rehearsal. Retention and deletion semantics are specified in RUNBOOK.md.


Signal activation additionally requires the same existing owner/provisioning revision; deletion during notification work must never recreate an enabled partial row. Configuration-only edits preserve the intended enabled state, and update/delete staging also requires the existing owner. This is a database publication fence; concurrent external notification edits still need reconciliation. Conversation content uses its own UTF-8 budget and metadata has a separate1024-byte budget, avoiding false overflow from JSON escaping.

## Infrastructure-only rehearsal

AppConfig.disable_agent_execution defaults false. When explicitly enabled, a CDK aspect embeds an unconditional bedrock:* and bedrock-agentcore:* deny in every created IAM role before provisioning. This includes lazy helper roles; the pinned CDK auto-delete provider emits a generic role with managed policies only, handled explicitly and checked by synthesis. Unknown generic IAM roles fail rehearsal synthesis. Normal application permissions remain unchanged. This prevents these roles invoking paid models/runtimes; it does not replace the review of CloudFormation execution permissions or protect against an authorised infrastructure change removing the deny.

Reviewed wildcard exceptions derive resource IDs from their concrete construct owners, retaining exact ARN suffix scope when the stack name changes. No resource/global wildcard suppression was added for the rehearsal.

Preparation maintenance replaces deprecated DynamoDB PITR configuration with point_in_time_recovery_specification and application Lambda retention custom resources with explicit log groups. All nine groups retain their /aws/lambda/<function-name> paths and14-day expiry; retained-data mode also retains the groups on stack deletion. This is verified for first deployment; an existing stack with unmanaged groups requires an import/migration review before update. The sandbox workflow already refuses existing application stacks.

CloudFront's default certificate ignores minimum_protocol_version. The ineffective setting is removed rather than presented as TLS1.2 enforcement. Default certificate semantics remain unchanged; stricter viewer TLS requires a custom domain/certificate and a separate reviewed change. Cross-stack reference strength is explicitly strong, preserving the previous default.

## Sandbox delegated authority

The sandbox's immutable application boundary is declared on every generated IAM role at creation and cannot be removed/replaced by its CloudFormation execution role. Role paths derive from the configured boundary ARN, separating this commissioning from root-path roles with similar names. First commissioning refuses a nonempty namespace; thereafter delegated role creation requires the exact boundary, mutations are bounded to owned roles, and PassRole is limited to the owned namespace and destination services. Human account administrators remain trusted. Neither path naming nor a Boolean approval flag substitutes for the required live ownership/policy checks.

The boundary is a ceiling, not a grant. It permits the existing scoped data/log/helper paths and explicitly denies IAM/STS/model authority. Finite provisioning policies are split within IAM's managed-policy size limit and embedded in the reviewed bootstrap template. AWS-managed S3 encryption is the explicit default, with no new customer KMS key. Generated resource IDs and unsupported resource-scoping APIs have declared account/region/global exceptions; the personal account must be dedicated to this rehearsal.

API execution logs join access logs at7-day retention. Their log group is created before stage logging begins. First rehearsal tracing is explicitly disabled to avoid automatic X-Ray service-linked-role creation; normal configurations retain tracing. Existing deployments need a log-group/role-path migration review; this delivery command only creates fresh application stacks.

## Application identity

The application is Ambient Engineering Cell, shortened to Ambient Cell in navigation. Its local SVG mark (frontend/public/ambient-cell.svg) represents connected agents inside a cell membrane with a budding successor cell. Teal, indigo and a warm emerging node express evolving intelligence as a visual metaphor, not a claim of autonomous self-improvement. The header, both sign-in layouts and favicon share this asset. Product identity is independent of hosting; upstream source copyright and technical AWS configuration remain attributed.


## Scoped operational agent activation

The infrastructure-only profile remains the default manual rehearsal contract: all platform roles deny model/runtime invocation,worker reserved0 and disabledqueue/scheduler. An explicit operational configuration may enable the existing product features while retaining the same resource identities. It binds one exact same-account/us-east-1 AgentCore runtime and the two existing exact ChatExecution/TaskExecution role ARNs. Only those callers receive InvokeAgentRuntime on that runtime and DEFAULT endpoint; direct Bedrock/IAM/STS authority remains denied on platform roles and every other platform role retains its AgentCore deny. The shared boundary enforces caller and resource restrictions in addition to role policy scoping. The old first-creation sealed rehearsal workflow must reject operational assemblies.

Operational job execution uses the account's unreserved concurrency pool and SQS maximum concurrency2; queue/scheduler are enabled. Ordinary non-operational mode retains reserved20,while no-agent mode retains0. Before activating schedules/signals,inspect persisted enabled schedules/signals and queuedwork; enabling a trigger can run old data. A separate reviewed UPDATE path must preserve base/Cognito/storage and reject unintended replacements.

The maintained agent is packaged from the root lock into a versioned LinuxARM64 Python3.13 CodeZip, with a typed AgentCore runtime stack deployed under explicit operator credentials rather than the constrained application CloudFormation execution role. Python3.13 is selected because current AgentCore lifecycle guidance no longer permits new Python3.11 deployment; the project retains its locked3.11 local baseline plus targeted3.13 compatibility checks. The runtime role/boundary permit only the selectedregionalmodel,publishedguardrail,versionedcodeobject,signal-uploadsbucket read/list,scopedlogs and metricnamespace. No shell,network-search,Git,MCP gateway or arbitrary AWS tools are added. Runtime logs are service-created; configure retention on the discovered group without a competing create-by-name resource.

The initial model is regional Amazon Nova Lite,which read-only readiness reports available and authorised without the configured Claude model's outstanding agreement. All four shipped tools are available: inspect_text,ask_human,list_s3_files,read_s3_file. Proposed initial bounds are512 outputtokens per model call,3 agentiterations,60-second idle and300-second session lifetime; these are execution bounds,not a billing cap. Guardrails remain required,with exact guardrail-version enforcement on model inference. Model exceptions retain safe categories rather than raw provider text. Registration stores a deployed runtime ARN after trimming only leading and trailing whitespace; embedded whitespace and every malformed value remain rejected. Registration does not install tools or grant authority. HTTP smoke alone does not establish runtime/tool execution,which needs separately observed hello-world,tool,job and handover outcomes after deployment approval.


The implemented model output setting is optional for existing configurations and rejects booleans/non-integers/out-of-range values outside1–4096. The operational package selects512. Direct runtime code targets Python3.13/AL2023-compatible ARM64 manylinux2_28 wheels from the root lock; Python3.11 remains only the repository's local compatibility baseline. Runtime stack synthesis uses explicit CLI credentials with no delegated bootstrap deployment/execution-role ARN in its manifest, preventing accidental use of the application-only provisioning identity. Its versioned S3 input and model/guardrail/S3 tool settings must match the reviewed package manifest before a live create/update.

Code-artifact role reads are version-specific (s3:GetObjectVersion plus exact s3:VersionId), distinct from signal-data reads. Runtime log discovery is regional and read-only; log-resource policy mutation/unified tracing is not enabled. The role boundary is size-checked before synthesis. A clean source label must include all copied executable package initializers and licence inputs, not only the agent subpackage.

The registration form's ARN example now matches the backend's AgentCore runtime contract, rather than a classic Bedrock agent ARN. Capability labels remain descriptive metadata; they do not install tools or expand permissions.
