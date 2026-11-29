# Session learning and improvement backlog

Use during repository development and maintenance. This is a triage record, not a second rule source or an application feature.

## Close-out procedure

Before final handover or context transfer, review the session's corrections, findings and verification results. Capture only material lessons with supporting evidence. Parse each pending entry by assigning one primary destination below, then apply authorised improvements or leave a concrete next action. Deduplicate against existing guidance. Record rejected/no-change items with a short reason; do not turn every incident into a rule.

| Learning | Primary destination in this repository |
| --- | --- |
| Durable instruction for agents changing the repository | Existing section in AGENTS.md |
| Phase task, blocker, progress or retained verification | docs/IMPLEMENTATION_PLAN.md or linked review/receipt |
| Resumption state | docs/SESSION_HANDOVER.md |
| Product requirement, runtime contract or design trade-off | docs/BRIEF.md, docs/DESIGN.md or an ADR, according to authority |
| Curated explanation or sourced context | Relevant knowledge page; regenerate graph |
| Reusable multi-step procedure | Existing skill; detailed examples belong in its references |
| Mechanically checkable failure | Owning validator and regression test |
| One-off, non-material or already handled event | No permanent change |

A backlog entry needs: ID, observed problem/evidence, destination, next action and status. Use pending, applied, rejected or blocked. For applied changes, link validation; for blocked changes, name the missing decision/capability. Keep raw conversation private. Existing task authorisation governs changes; do not silently expand scope or alter shared skills.

This is an agent close-out procedure. There is no automatic session-end hook, semantic parser or scheduled process. Abrupt interruption may prevent close-out; the resuming agent should triage pending items before starting new work.

## Backlog

Application branding: use one local SVG asset for login, header and favicon. Remove vendor product presentation while retaining source licence/copyright attribution; do not confuse application administrator support with vendor account support.

Smoke run40419573577 passed all seven executed checks but failed because three authenticated checks were skipped. Applied at the shared harness and both adapters: explicit basic mode with limited acceptance; default authenticated mode still requires a token. Regression tests cover both success paths and rejected access. No live rerun is claimed.

| ID | Problem / evidence | Destination | Next action / status |
| --- | --- | --- | --- |
| L01 | Independent rule review deducted points for duplicated supporting instructions; see agent-rule-quality.md | QUALITY.md and SESSION_HANDOVER.md | Applied: QUALITY reduced to verification procedure/limits; HANDOVER policy replaced by links. Independent review 19/20; minor repetition remains, see reviews/agent-behaviour.md |
| L02 | Editorial scores and structure tests do not demonstrate agent decisions | Rule quality behavioural evaluation | Applied: three fresh-agent read-only decision trials passed fixed criteria; see reviews/agent-behaviour.md. Actual execution trials remain outside this result |
| L03 | Session learning was being appended as repeated rules | AGENTS.md and this procedure | Applied: one close-out routing instruction; documentation/staged knowledge and 47-test suite checked locally |
| L04 | Independent trial noted weaker material-change wording in receipt procedure | WORK_PACKAGES.md | Applied: aligned with changed-candidate acceptance; housekeeping review and checks recorded in PR |

| L05 | Independent review found old checkpoint replay could overwrite a newer job result | Worker ownership and mocked regression tests | Applied: conditional turn ownership and atomic publication; independent re-review and 38 focused tests pass. Full candidate acceptance remains separately tracked |
| L06 | Local mocked success cannot establish managed AWS delivery or IAM behaviour | ADR 0013 and evidence receipts | Applied: separate mocked claims from deployment claims; all live tests excluded from this work |

| L07 | A development uv command can replace an installed package while a runtime suite is running | Makefile and DEVELOPMENT.md | Applied: isolated .venv-runtime and installed-path cold guard; invalidated the shared-environment attempt and reran the combined candidate |

| L08 | The former UBS inventory covered only six scaffold modules, so it could not support an application scan claim | config/ubs.json, QUALITY.md and inventory regressions | Applied: actual maintained roots, raw hashes and independent exhaustive critical/warning disposition; no zero-finding claim |
| L09 | File splitting left an empty root package and historical prose still saying source was absent | ADR0015, README, DESIGN and phase R | Applied: one installed implementation, explicit used effect ports, current ownership and capability limits; original source retained in history |

## Jobs clarification follow-up · 29 November 2026

The worker admission check leaves a gap if a later write checks only the execution owner. Floci reproduced stale conversation append and stale result publication after a newer clarification replaced the receipt. The owning [design](DESIGN.md#10-ui-and-communications) and verification checks must cover each write at its atomic boundary. Producer activation stays gated by the [implementation ledger](IMPLEMENTATION_PLAN.md).

The documentation checks run during the Jobs work did not detect an October-dated OKF handover or missing agent assignment records. Refresh [current OKF context](../knowledge/context/current.md) on scope or capability changes and keep [work packages](WORK_PACKAGES.md#jobs-saved-result-admission-fences--29-november-2026) tied to observable outcomes. The structural checks verify the graph and links. The resumption review also checks whether the dated context describes the current milestone.

## Source

Adapted from OpenAI's [Iterating Development Workflows with Codex](https://developers.openai.com/cookbook/examples/codex/iterating-development-workflows-with-codex), especially improvement ownership and materiality. Its example distinguishes repository rules, phase records, skills, references, validators, tests and no change. We retain this repository's filenames and authorised workflow rather than importing the example's full harness or approval process.

## Blueprint opening wrap · 25 October 2026

The user clarified that the dense opening should wrap with its SVG, rather than be shortened. Retained all prose and diagrams; the opening alone uses a floated diagram at desktop widths and stacks below 1100px. The layout review owns verification and limitations. No architecture or capability decision changed.

## Strict rule audit · 25 October 2026

Reviewed merged main70a21a1 in an isolated worktree. Fresh automated quality and installed runtime checks pass; full compliance sign-off is withheld for stale present-tense records, missing visual acceptance and current scanner disposition reconciliation. Findings and evidence boundaries are owned by reviews/maintained-refactor.md, with hashes in the immutable merged audit receipt in Git history. Provenance and licence material are purposeful retained files; no duplicate upstream runtime was found. Historical receipts must remain revision-bound rather than rewritten as current acceptance.

## Audit remediation · 25 October 2026

Assigned SR01, UBS01 and VIS01 to isolated agent worktrees with root integration ownership and a separate read-only reviewer. SR01 reconciles merged PR6/7 current status without rewriting historical evidence. UBS01 compares actual detector sites and complete source inventories; equal counts alone were rejected as insufficient evidence. VIS01 addresses the small labels exposed by desktop browser inspection rather than claiming static lint establishes visual acceptance. Final acceptance is recorded in the implementation ledger and existing maintained-refactor/UBS reviews; runtime, live-service and security-certification boundaries remain unchanged.

## Consolidation and directory retirement

The owner rejected proliferating review/receipt files. Pending assignment notes and calculator outcomes are consolidated into existing plan, quality and UBS records. The imported README’s useful operational material has one RUNBOOK owner; new Lambda source identity, checks and synthesis share one OKF page. DIR01 checked all tracked top-level directories: maintained runtime, deployment assets, infrastructure, frontend, test layers, documentation/presentation and knowledge have distinct current owners. The duplicate authored site logo is retired in favour of generating the site asset from docs/img/logo.svg. No other agent worktree or ignored build output is deleted.

Owner correction: retire the calculator example rather than extend its evaluator isolation. Replaced it with deterministic bounded text metadata, removed dead code/dependency/tests and migrated current callers. No additional ADR or review file is created; existing ownership/design/quality records carry the change.


## Runtime quality review —25 October 2026

Hundreds of file/reference/complexity checks did not expose strict-boolean consent, signal provisioning, swallowed listing outages or aggregate item growth. Targeted counterexamples reproduced those defects. Ownership: ingress validates control types; signal/notification owners expose reconcilable failure; queue checkpoint owner fences uncertain retry; shared append guard bounds every conversation writer; CDK owns real alarms and retention/deletion policy. Evidence counts remain inventories, not production sign-off. Do not log external exception text or request bodies to compensate for missing correlation. The existing rules already require meaningful failure-boundary tests; this lesson needs owning implementation/tests and runbook changes, not another global rule file.


## Signal/Unicode regression follow-up

PR13's green tests missed configuration-only updates, deletion between notification work and activation, and valid non-ASCII boundary inputs. Targeted emulator probes reproduced all three. Fix the existing signal/append owners and add observable final-state regressions. Database activation/staging must require the existing owner, with a provisioning revision fence on activation. Content bytes and metadata bytes are separate budgets. No new global rule or report file is needed; these cases belong in the owning quality contract.

Deployment review: keep provider adapters thin and reuse one smoke implementation. Distinguish runner source identity from deployed provenance and AWS workload identity from Cognito application identity. Missing sessions must remain visible incomplete acceptance. Separate role names require genuinely separate permissions and assume-role paths.

Delivery review lessons: preflight absence is not atomic first-create authority; inspect the immutable reserved stack before executing a prepared change set. CDK preparation can fail before reservation/change-set IDs are captured, so retain attempted names and bounded recovery diagnostics. Persist phase/checkpoints and original failure without raw provider exception text; failed diagnostic reads must not hide it. Adapter sign-in failure after verification must leave deployment visibly incomplete, and preparation failures need retained reports too. The shared delivery owner and both adapters own these regressions; the ledger tracks acceptance. Cleanup must tolerate missing stacks after partial provisioning. Model denies belong on roles at creation, including actual synthesized helpers. Seal asset references as well as manifests; reject external sources. Provider-local locks do not coordinate migration and credential lifetime must bound observation.

Target account and caller/delegated role identities now come from provider variables, with missing/wrong-account configuration rejected. Workflow literals have been removed at the user's request; templates and receipts still identify the actual target at execution.

Prepared dependency findings must be resolved from advisory paths, not npm audit fix --force. Router remediation required a supported major migration, with mocked navigation/browser proof. An ignored CDK property is not an enforced control: preserve the TLS limitation when removing its misleading setting. IAM review must cover the actual manifest-selected roles, not only separately configured ARN variables. Every changed assembly needs a fresh approval digest.

Bootstrap preparation must use provider handler permissions as evidence rather than guessing CRUD grants. These permissions cover optional properties and still need scoping. Do not generate an attachable Resource:* policy from the inventory or present a review draft as commissioned IAM. Direct DeleteStack denial does not prevent destructive updates.

B01 closes the implementation gap with actual scoped policy documents and boundary-bearing roles. Initial review caught escalation through pre-existing matching role names: namespace isolation, existing-boundary mutation conditions and mandatory empty-path inspection are required together. IAM PassRole has no supported boundary condition; do not invent one. Public AWS service references corrected API names that were not IAM action names and identified APIs requiring broader resources. Real module CLI execution is part of verification, because importlib-only tests can hide script-path failures. PowerShell/AWS execution remains external acceptance, never implied by local syntax/string checks.


Live CloudFormation permission validation differs from IAM syntax validation: resolving an AWS::SSM::Parameter::Value template parameter uses the CloudFormation execution role and may call GetParameters. Check this bootstrap read independently of provisioning-handler schemas and application-prefix SSM permissions; preserve the exact parameter scope. A failed change-set preparation may leave REVIEW_IN_PROGRESS, so inspect before retrying the first-creation-only workflow.


Do not equate an allowed IAM simulation with a real service authorisation: manually supplying a context key assumes the value that may be missing or different in the failing request. State this uncertainty. Any condition removal is a security tradeoff requiring narrowly scoped resources, preserved trust/boundary controls, explicit review and live verification rather than a claimed root-cause fix.


Check implicit helper physical names against actual IAM resource patterns, not only explicit application names. CDK-generated Lambda layer names can remove hyphens despite construct/stack prefixes. Prefer explicit owner-controlled names and synthesis tests linking the resource ARN to the real policy; do not broaden account-level Lambda authority to accommodate accidental names. Distinguish the first CREATE_FAILED reason from cancelled sibling resources.


For generic API Gateway logging-role errors, inspect both STS and subsequent Logs CloudTrail events. Correct trust and an attached managed policy can still be capped by a permissions boundary; here actual Logs evidence identified the service validation group /aws/apigateway/welcome outside normal execution/access log prefixes. Add only the evidenced action/resource with a logging-role principal constraint, preserving application log scopes. Treat service validation resources as explicit residual inventory. The consolidated review found only the evidenced CreateLogGroup expansion: historical helper counts do not justify LogRetention permissions when the sealed assembly contains no such helper. The namespace validator correctly refuses retained roles; separate policy/template diagnostics do not replace its full pass. The ledger owns the dated evidence and the runbook owns refreshed dependency/approval gates. Windows tooling limitations require no portability remediation because subsequent work runs on Linux.


A valid action/revision pair does not validate the rest of a saved receipt. Validate the complete bounded schema, including nested observations, before retaining it; unknown fields reset the report. Receipt storage can also fail while handling another exception: guard initialisation and finalisation at the CLI boundary, preserve the original error classification where available, and never allow Python's implicit exception chaining to disclose provider text. A safe incomplete summary and nonzero status are preferable to false success when the artifact cannot be saved.


The second welcome trace demonstrates why fixing a service validation probe one action at a time causes repeat rehearsals. Use the documented managed-service logging contract as the candidate boundary ceiling, scoped separately to the validation group and its streams and to the expected role. Distinguish observed calls from intentionally added contract actions, and disclose shared welcome-event read/write and residual storage implications. Keep deletion/retention authority out of the service role and require human review plus actual live acceptance.


External Lambda layers require deployment identity reads even when their library is a normal application dependency. Deployment40248527130 exposed the pinned Powertools version ARN outside the execution policy's own-account prefixes. Preserve the publisher/version/runtime identity when reviewing source assets; the owning policy now has an exact versioned read grant and negative ARN/action regressions. Scope this as deployment access, not application runtime authority or a boundary expansion. No additional global rule or duplicated report is needed.


A CloudFormation DELETE_COMPLETE event did not prove helper logs stayed deleted: during rollback40248527130 the S3 cleanup helper recreated its explicitly named group, and retry40250815356 failed early name-conflict validation. CloudTrail and delayed stream ingestion distinguish that residual from a new IAM failure. Existing cdk-nag/AwsSolutionsChecks passed because a static template check does not observe delayed AWS log delivery or residual name conflicts. Prevention belongs to infrastructure/operations.py and focused helper-role/lifecycle regressions; the runbook owns exact-name residual and producer/dependency checks before approved cleanup. Keep deployed observations, candidate synthesis checks and future live rollback acceptance separate. The old source-bound assembly digest cannot approve a repaired source; no diagnostic or test result authorises deletion, a namespace bypass or an automatic retry.


## Operational verification and runtime packaging —27 October2026

An explicitly supplied empty `--approved-sha256` must select verification and fail; testing its truthiness instead selected sealing and could rewrite the existing receipt. The CLI owner must choose by option presence (`is not None`), with a subprocess regression proving malformed/empty approvals neither reseal nor alter the receipt. Root repair379240d and its independent CLI/operational tests are recorded in the ledger; this does not waive the remaining combined runtime gate.

Leaf and descendant symlink checks do not protect a packaged input whose ancestor directory is itself a link. The runtime source owner now checks every component of each approved input path before staging, plus descendants, so a linked source parent cannot silently import content outside the committed input inventory. Keep the lock, entrypoint, package initializer and licence among the bound inputs. These are input-boundary repairs, not permission to read or publish unrelated files.

Excluding host launcher scripts and bytecode from an ARM64 runtime ZIP also requires reconciling dependency `.dist-info/RECORD` entries. The packager removes only entries for intentionally excluded launchers/bytecode, sorts the remaining records, and rejects other missing references instead of silently accepting a broken package. Repeated identical ZIP hashes and ARM64 ELF headers verify reproducibility/architecture at packaging time; they do not prove live AgentCore execution. The existing build owner and regressions retain the fix; no separate report or generic instruction file is needed.

AgentCore's current MMDSv2 requirement is not represented by the CloudFormation Runtime schema or CreateAgentRuntime request,only by UpdateAgentRuntime. Treating stack completion as readiness would therefore create a runtime that cannot be invoked. The release plan now exposes the exact post-create update,binds every repeated setting including explicit platform V1 to the reviewed template,persists intent before the API call and verifies V1,MMDSv2 and DEFAULT endpoint state. A deterministic token does not make an unknown acknowledgement safe to replay; read reconciliation remains mandatory.

The live Runtime CloudFormation handler returned the runtime ID for `Ref`, despite
the documented ARN return. Readback accepts that ID only when it matches the
separate runtime ID output, constructs the account/region ARN, and verifies it
against AgentCore before using it.


## Repeatable release corrections —27 October2026

The feature PR supplied code and a manual runbook but did not complete the user's request for repeatable deployment. The owning release workflow now separates source-bound preparation, approved asset/change-set planning, approved execution and verification; both providers call one Python owner. AWS CLI remains read-only debugging. GitLab retry transport must restore the failed attempt's artifact rather than silently using only an upstream successful job. Operation-report validation must recognise the same phase and change-set names emitted by cloud execution,otherwise finalization can discard valid failure evidence. Verification must persist only sanitized summaries at every intermediate checkpoint and distinguish infrastructure verification from requested feature acceptance. These contracts belong to the release tests, RUNBOOK and GITLAB, not a new policy/report file.

Live commissioning exposed a validator/synthesis mismatch: CDK emits an explicit
empty managed-policy `Description`, while the snapshot checker omitted that field
from its expected object. Exact validation must model generated defaults rather
than discard them; the source validator and snapshot regressions now require the
empty value and reject changed, missing or additional policy properties.

Live runtime creation then exposed a permissions contract that was newer than the
initial source review. CloudFormation's live Runtime type declares
`PassCapacityProvider` and `CreateServiceLinkedRole` for create, even for the
reviewed PUBLIC request with no capacity-provider configuration and a precreated
runtime-identity role. The release ceiling must model those handler dependencies
directly: regional permission-only capacity passing and one ARN/service-conditioned
identity SLR grant. Removing Apply's broad create deny is safe only because the
same exact document remains its permissions boundary and counterexamples prove all
other IAM create actions stay outside it.

A subsequent create remained denied. The actionable message was in CloudTrail's
`responseElements.message`, not its `errorMessage`: AgentCore checked
`CreateAgentRuntimeEndpoint` against the regional account's `runtime/*` before
the named runtime existed. The endpoint-create grant now uses a wildcard resource
with the same regional, CloudFormation-first, stack and logical-ID creation
conditions to fit the IAM managed-policy size limit; this is broader than an
account-specific ARN and must be evaluated accordingly. The speculative
ViaAWSService change was retired.

The first bounded runtime create also showed why initial commissioning and later
ceiling maintenance need different owners. Recreating the eleven-resource stack
would conflict with retained runtime identities, while allowing the routine apply
role to edit its own boundary defeats the ceiling. The administrator update path
therefore binds the approved historical creation to a fresh desired packet and
permits only the reviewed apply-boundary document transition.

A failed first-create runtime stack is not a safe retry reservation. Even when its
only logical resource is `DELETE_COMPLETE`, removal needs an approval-bound owner
that proves the service-created runtime, workload identity and log group absent,
keeps the immutable ZIP version, and records deletion intent before releasing the
stack name. This belongs beside administrator recovery rather than in AWS CLI
mutation instructions or a broad cleanup script.


## GitHub release commissioning findings —27 October2026

Existing CDK deployment-role trust accepted only the old deployment identity,and that delegated role also had execute authority. Adding plan-role assumption would either fail or blur planning/execution powers. The operational planner now publishes sealed file assets and creates change sets directly,with conditional writes and no legacy-role assumption/trust change. Real bucket inspection also showed AWS-managed S3 KMS encryption: runtime code-read permissions must include the exact key/S3/account/context grant,with encryption state sealed and rechecked.

Independent review caught default textual GitHub subjects in the initial new-role proposal. This repository actually uses immutable subjects; GitHub customization API and existing AWS trust confirmed repo:j3brns@145933556/ambient-engg-cell-public@1432605582. The new source binds those identifiers without changing customization or old trust. Apply's ability to rewrite named runtime/application policy ceilings is privileged administrative authority; source approval and protected assumption are material safeguards and must not be described as IAM-enforced policy-content constraints.


## Immutable IAM ceiling ownership —27 October2026

The prior commissioning design correctly disclosed privileged Apply access,but writable runtime role+ceiling allowed delegated account administration. The owner requested removing that authority. Stable IAM now belongs to a separate admin stack; routine stacks cannot own it and routine profiles explicitly deny IAM administration. PassRole must be audited through the delegated executor's source-defined effective denies,not only the direct actor policy or a fresh captured snapshot. Routine app planning must stop before writes when an admin boundary transition remains. IAM permission boundaries do not universally constrain resource-policy session grants,so acceptance claims remain limited to immutable IAM ceilings.


## Private repository release authority —27 October2026

GitHub rejected the proposed environment protections on the private repository's current plan. The owner selected a local SSO release path,not public visibility or a review bypass. Each action uses a distinct bounded role trusted by the exact Identity Center permission-set role and bound to its immutable RoleId; role credentials stay in memory and administrator fallback is forbidden. This protects routine role sessions but does not sandbox hostile code running as the local administrator user. Unverified legacy GitHub deploy/destroy trust is a separate issue; do not change it without explicit approval.

PR33 lesson: a regression that imports a platform Lambda module belongs in `checks/platform`, whose runtime check installs platform dependencies. The default Quality suite intentionally uses only the development dependency group; adding an AWS SDK dependency there solely for a platform regression would blur that boundary. Exact-head Linux CI remains the acceptance evidence.
