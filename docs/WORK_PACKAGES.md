# Development work packages

Use this procedure when delegating repository development or maintenance to agents. Product execution contracts belong in DESIGN.md.

## Assignment contract

Copy this template into the issue, PR description or a linked development record before implementation. Agree observable acceptance criteria; revise scope explicitly rather than silently changing the target.

```yaml
id: DEV-0042
objective: Observable result
exclusions: Explicit boundaries
inputs: [requirement or ADR links, starting revision]
owner: Assigned writer
workspace: Separate worktree or clone path
branch: Unique development branch
allowed_scope: [owned files or components]
acceptance:
  - Observable outcome and relevant check
integration_owner: Named coordinator
```

A stable work-package ID supports handover. A unique suffix may distinguish retries or workspace names; a UUID does not grant ownership or prevent conflicting edits. No runtime leases, claim service or new contract framework are required for this development process.

## Completion receipt

Append a concise receipt when handing back the work:

```yaml
work_package: DEV-0042
candidate: Full commit SHA
outcome: passed | failed | blocked | needs_decision
checks:
  - criterion: Acceptance criterion
    command_or_review: Actual command or review method
    result: Actual outcome
    evidence: CI run, retained log or review link
changes: Brief description
limitations: Unverified behaviour and residual risks
reviewer: Independent reviewer and review reference
```

The alternatives above describe permitted values, not executable YAML validation. Have an independent reviewer assess the receipt; no automated schema or receipt enforcement is implemented. A receipt is a completion claim, not merge authorisation. The verifier compares each agreed criterion with the candidate and evidence. Missing, skipped, cancelled or stale required checks prevent a pass. A blocked external check remains blocked, even when local tests pass. Record residual risks separately from the outcome.

If no commit exists, identify the exact staged snapshot or patch digest and label all evidence local/provisional. Do not invent a SHA or claim protected acceptance. Record command, environment and retained result references so the next agent can inspect the evidence. A changed candidate requires fresh acceptance; protected remote CI and human review govern merge.

## Isolation and integration

Every concurrent writing agent uses a separate worktree or clone, branch and Git index. Disjoint file allocation in a shared checkout is insufficient: staging, resets, formatters and generated files still collide. Read-only reviewers may share a checkout provided its candidate remains fixed during review. Otherwise supply an isolated candidate checkout.

One coordinator owns the integration branch and workspace lifecycle. Record the assigned workspace/branch before starting; check for existing paths/branches and never reset or delete an occupied workspace to reuse its name. After interruption, preserve changes and explicitly reassign ownership before resuming. Never remove another agent's worktree while it may still be active.

Allocate shared outputs such as lockfiles and the knowledge graph to one integration owner. Integrate candidates serially, resolve conflicts at the owning component, regenerate shared outputs and verify the combined candidate. A clean textual merge does not establish behavioural compatibility. A moved base or revised candidate requires reassessment of affected evidence.

See [agent rules](../AGENTS.md), [quality checks](QUALITY.md) and [handover](SESSION_HANDOVER.md).

## Jobs saved-result admission fences · 29 November 2026

Start from merged worker fence `e473641`. The integration owner combines the isolated candidates serially and owns shared OKF output. Producer activation and AWS deployment are outside these assignments.

| ID | Assignment and workspace | Acceptance |
| --- | --- | --- |
| HND-SAVE | Backend writer, `ambient-saved-admission` on `fix/saved-admission-writes` | Compare the current admission and bound message in the conversation transaction and final status write. Preserve unmarked behavior and same-message recovery. |
| HND-FLOCI | Contract writer, `ambient-saved-fence-contract` on `test/saved-admission-floci` | Reproduce stale append and stale publication against the baseline. On the integrated candidate, show that the newer conversation and job survive both cases. |
| HND-REVIEW | Independent reviewer, read-only | Check both atomic write boundaries, error handling, and the unchanged producer marker. |

Receipts: HND-SAVE `3861091` passed 280 local platform tests. HND-FLOCI `9b01bc4` reproduced both defects on the baseline and passed all 25 pinned Floci contracts with the backend candidate. The emulator uses real DynamoDB and SQS requests against local Floci and scripts AgentCore. HND-REVIEW inspected `3861091` and found no blockers in either atomic write guard or the legacy path. These results do not establish live AWS acceptance.

See the [implementation ledger](IMPLEMENTATION_PLAN.md) for the remaining rollout gates.

## Linux commissioning reporting · 25 October 2026

Starting revision: `13294734439fc819a00139eec5cbfe10f8911721`. Root owns serial integration in `/home/julesb/ambient-engg-cell-public`, branch `review/linux-commissioning-reporting`, shared outputs and combined verification. Every writer has a separate worktree, branch and Git index. No cloud mutation, PR merge, namespace bypass or Windows portability work is authorised.

| ID / owner | Workspace / branch | Owned scope | Observable acceptance |
| --- | --- | --- | --- |
| REP01 / reporting | `/home/julesb/ambient-reporting` · `work/reporting-core` | Delivery/reporting owner, focused core tests, QUALITY | Durable sanitized operation JSON across preparation, create/delete, timeout and diagnostic-read failures; original failure preserved; unknown outcomes incomplete |
| ADP01 / adapters | `/home/julesb/ambient-adapters` · `work/reporting-adapters` | GitHub/GitLab adapters, adapter tests, DEVELOPMENT/GITLAB | Both providers retain preparation and pre-execution/sign-in failures; verify success cannot imply deployment success |
| DOC01 / docs | `/home/julesb/ambient-docs` · `work/commissioning-docs` | IMPLEMENTATION_PLAN, RUNBOOK, SESSION_REVIEW, SESSION_HANDOVER | Supplied Windows-only findings reconciled into existing owners, historical evidence distinguished from refreshed Linux checks; explicit approval sequence retained |

Serial integration receipts: DOC01 commits39ed834/79a17d0 were integrated into existing owners; REP01 commit22f2019 and ADP01 staged patch SHA256 `36fca9daafdbcea9a77c8a350124b2d91126b8b0e9a41bff6d2b116e1b01e1b3` were integrated as candidate `5d81a17c5e06873aabba141da76d2e3073ac894d`. ADP01's isolated staged documentation guard required REP01's QUALITY update; the combined staged guard passed without bypass.

Independent read-only reviewer `/root/review` used `/home/julesb/ambient-reporting-review` at that fixed candidate:34 focused core/adapter tests passed, both YAML adapters parsed, no blocking defect found and worktree remained clean. Combined Linux `make check` passed112 tooling tests plus lint/format, size, architecture, docs/knowledge, package and pinned UBS checks. Runtime checks passed247 platform/81 infrastructure/46 agent tests with91.86% core branch coverage and SDK-denied installed imports; runtime source is unchanged by this candidate. Generated-site build/inventory/local-link checks passed. Retained local logs and raw scanner/source artifacts are under ignored dist/verification and dist/quality. Outcome: local criteria passed; remote protected CI, provider execution and cloud acceptance remain unverified. Local checks remain provisional; protected remote CI and human review govern merge.


Resumed integration: published205e053/treefc851409 was reconstructed exactly in isolated `/workspace/scratch/6305d1d37048/ambient-linux-commissioning` on the same named review branch; the original operator workspaces were untouched. Root owns serial security corrections and shared outputs. Read-only reviewers cover reporting security, provider parity and CDK/evidence scopes. Security re-review passed38 sandbox tests and the two independently reproduced counterexamples after repair; provider review passed5 adapter tests; actual generated-CDK review verified resource/role/helper counts, names, boundaries/denies and file hashes. These receipts cover local code/build behavior. Remote CI, operator environment freshness and cloud acceptance remain separate.


## Exact Powertools layer read · 26 October 2026

LAYER01: owner layer_policy in `/home/julesb/ambient-layer-access`, branch `work/powertools-layer-read`, isolated index, based on merged PR23/source150f60c. Own bootstrap_policies.py, its focused policy tests, DEVELOPMENT and QUALITY. Root owns integration in review/linux-commissioning-reporting, cloud execution and all other records. Acceptance: only lambda:GetLayerVersion on the exact us-east-1/account017000801446/Powertools Python313 x86_64 layer version7; append to execution statements so policies1/2 and application boundary remain unchanged; preserve all denies. Independent reviewer remains read-only. No deployment retry, stack cleanup or source PR merge is authorised by this task.

LAYER01 receipt: agent candidatee9aaa803 integrated serially asd6d7fe9. Exact live-snapshot comparison shows execution policies1/2 and application boundary unchanged; policy3 gains only ReadPowertoolsLayerVersion (2,636characters).36 focused bootstrap tests and89 full infrastructure tests pass; combined make check passes116 tooling tests, lint/format,size,architecture,docs/knowledge,package and pinned UBS. Independent read-only reviewer /root/review accepted source/packet and the single-resource in-place change set with12 parameters preserved. Direct Access Analyzer and CloudFormation validation passed with no policy findings. This is an existing execution-policy update, not a first-commissioning empty-namespace validator pass; application namespace/resources are preserved. Live outcome belongs to the implementation ledger.


## Helper log lifecycle repair · 26 October 2026

LOG01: helper_lifecycle owns infrastructure/operations.py and necessary helper-control code, focused infrastructure regressions, QUALITY and DEVELOPMENT in `/home/julesb/ambient-helper-lifecycle`, branch `work/helper-log-lifecycle`, separate index from source6d59695. Root owns serial integration, all other documentation, generated outputs and cloud actions. Acceptance: explicit CloudFormation-owned helper log groups retain existing retention/names and creation dependencies; real helper roles cannot recreate groups but retain stream/event writes; existing boundary/no-agent denies and all synthesis modes remain valid; existing cdk-nag checks pass without new broad suppression. No new helper or permissions expansion. Static tests do not prove live rollback. Read-only reviewer assesses fixed candidate; protected review and concrete cloud cleanup/assembly approvals remain separate.

Parallel LOG01 support requested by owner: residual_audit performs read-only scoped live/assembly residual inspection from detached `/home/julesb/ambient-helper-audit`; review independently assesses helper IAM/lifecycle scope and then the fixed candidate without writes; helper_docs owns only RUNBOOK/SESSION_REVIEW in `/home/julesb/ambient-helper-docs`, branch work/helper-log-docs, isolated index. Root retains sole cloud mutation and integration authority. No two writers share an index or generated outputs.

LOG01 receipts: helper_lifecycle4d08117 integrated as6dd7222; helper_docs075ba33 integrated asa7bfde9; residual_audit retained scoped read-only evidence in its isolated worktree; review accepted fixed6dd7222 after81 independent tests. Root combined gates passed116 tooling/247platform/94infrastructure/46agent tests and91.86% branch coverage; actual offline preparation and sealed-file/template comparison passed. All five new regression cases fail against baseline. PR24's remote checks passed and it merged as433123a. Approved cleanup is complete; new merged-source preparation40254207494 passed actual artifact and independent review plus the unmodified validator. Its remote digestbcc948173998cb1b8718e2161c360548383dd3bd9011936dac53393d996c0cf2 awaits deployment approval. No live rollback prevention or application deployment success is claimed by these tests.


## Quota-safe infrastructure rehearsal · 26 October2026

CAP01: rehearsal_capacity owns job_functions.py,operations.py,infrastructure fixture/regressions and DEVELOPMENT in isolated `/home/julesb/ambient-rehearsal-capacity`,branch work/rehearsal-capacity,index. Gate: no-agent mode explicitly disables job execution with reserved0 and disables its SQS/scheduled triggers; normalreserved20/triggers,logical IDs,model denies/helperlogcontrols/boundaries stay intact. ASM01: assembly_gate owns delivery/assembly validation refactor,tooling tests and QUALITY in `/home/julesb/ambient-assembly-gate`,branch work/assembly-rehearsal-gate,index. Gate: bad or incomplete no-agent assembly fails offline before SDK clients; no quota/IAM read grants. capacity_audit performs scoped read-only quota/resource/layer/dependency checks from detached `/home/julesb/ambient-capacity-audit`; review independently checks design andfixedcandidate. Root owns serial integration,sharedoutputs,otherdocs and all cloud mutations. AWS's locally installed official aws-cdk v2 skill (pinned toolkit revisione8c630949189f03b3dd77388c86b06a7f2f911a9) informs troubleshooting; explicit session permissions and fixed rehearsal constraints take precedence over generic re-deploy/bootstrap advice.


## Repository-managed live agent features · 27 October2026

User scope expanded from a Chat-only hello-world to opening the existing agents/Chat/Jobs/handover/S3tools/signals/schedules features. Root integrates serially in `/home/julesb/ambient-live-chat`,branch feat/live-chat-hello-world,from current main7fe0e48, preserving later smoke/UI changes and live stacks. AUTH01/chat_permissions owns operational AppConfig,platform IAM/boundary/controls,bootstrap review inputs,infra regressions and DEVELOPMENT in `/home/julesb/ambient-chat-permissions`,branch work/live-chat-permissions. RT01/agent_runtime owns versioned ARM64 direct-code packaging,typed runtime stack,agent token/output controls,runtime tests and QUALITY in `/home/julesb/ambient-chat-runtime`,branch work/live-chat-runtime. READ01/chat_readiness uses detached `/home/julesb/ambient-chat-readiness` for read-only model/runtime/guardrail/quota readiness. Root owns DESIGN,RUNBOOK,ledger,handover,review orchestration and all cloud writes. No two writers share an index; protect existing worktrees.

Acceptance: no-agent defaults unchanged; operational profile explicit and exact-runtime/two-caller scoped; normalcap20 preserved,active low-quota mode unreserved+SQSmax2; guards/denies preserved elsewhere; root-lock reproducible supported-runtime ARM64 package; all4 shipped tools only; selectedregionalNovaLite+versionedguardrail; no automatic invocation/subscription/unreviewedCLIrole or source merge. No AWS mutation is authorised by these work-package assignments; concrete IAM/runtime/update candidates require the owner's live-change approval.

AUTH01/RT01 changes integrated serially through410dd05; operational packet90ccbe6 and nag6365784 were followed by source-binding/reproducibility repairs08a40e6, approval bindingac0f084 and empty-approval379240d. Documentation receipt19fe9c8 integrated as5cfae14. Runtime diagnostic/timebound receipt923f859 integrated as3323a5e;176 combined infrastructure tests and66 agent tests pass. Read-only review reproduced and closed both empty-approval and sidecar-metadata blockers. Root owns final scan/publication evidence and future approved cloud actions; all worker worktrees remain preserved.


## Repeatable operational release —27 October2026

Owner requested replacing manual activation with a checked-in repeatable workflow and explicitly restricted AWS CLI to read-only debugging. Root owns scripts/operational_release.py, existing reporting extensions, CLI tests and runbook/integration. Operational_packet owns sealed preparation and configuration in an isolated release-packet worktree; agent_runtime owns CloudFormation/S3 transactions and resume tests in its isolated release-cloud worktree; adapters owns matching provider jobs and provider tests; chat_readiness owns bounded optional acceptance and verification tests. Review remains read-only against fixed candidates. Separate branches/indexes and serial cherry-picks preserve all existing worktrees. No live cloud mutation or PR merge is authorised by this implementation assignment.

Serial receipts: adapterscc06c4d/3f722b0 integrated asc4a8232/dc628d2; GitLab resumetransport7b0e262 as3e32026; cloud75b93a7 as1cadb6f; boundedverification4c30ee3 asf72aade; packet3e6cdb2/6d6d6e2 as76cb9d8/a7c8ef0; liveauthorization4614580 asb07378a. The former reviewer owned only the isolated live-verifier implementation; chat_permissions supplied independent read-only review of the integrated packet/IAM/acceptance code. Root retains integration and generated-output ownership. No worker invoked AWS or models; root's actual prepare acceptance used AWS reads only.


## GitHub release commissioning packet —27 October2026

Root integrates in /home/julesb/ambient-release-commissioning,branchfeat/operational-release-commissioning,from mergedPR28/main e6b4b81. agent_runtime owns direct sealed asset publication and encryption drift checks in isolated branches; operational_packet owns exact KMS discovery/runtime scope in isolatedwork/runtime-code-kms; chat_permissions owns pure action-policy generation/counterexamples in isolatedwork/release-permissions. Root owns typed commissioning stack,offline GitHub request/approval packet,tests and existing owning documentation. Separate indexes/worktrees and serial cherry-picks preserve earlier work. The owner selected GitHub only. All AWS diagnostics use read-only AWS CLI; no IAM/provider/environment/resource mutation or source merge is authorised by this preparation task.


## Stable admin ceilings —27 October2026

Root integration /home/julesb/ambient-admin-ceilings frommain6ab81f44 ownsCLIadminhandoff,docs and verification. Infra/operational_packet owns runtime_access/runtime-only stack/adminIAM; permission/chat_permissions owns explicitroutine IAM denies and sourceexecutor contracts; packet/adapters owns mandatoryfrozenadmin snapshots/sourceCIprofile checks; cloud/agent_runtime owns routine scope/admin gate/live executorproof. Independent reviewer remains read-only. All useisolatedbranches/worktrees/indexes; no cloud/IAMchanges are authorised by implementation. Profileambient is debug-readonly. Earliermutable-IAM eight-resource packets are retired.

Receipts integrated serially: infra3ae6eb2 as27cfa58; packet2a9762b/5cd4817 as18f2e85/fe0adc5; cloud164b5fd/af4c9d0 as7bfba70/62388b8; permission5f71a2a as390758d; sourceCIproofdc60458 asa544a1a; policydedupfa1cb49 asa00f641; rootadminhandoff502b392. Reviewer's fixed-candidate security and scanner receipts found no blocking IAM escape path; full local gates pass. No worker called AWS; rootdiagnostics were read-only.


## Private local SSO release —27 October2026

Root integrates in /home/julesb/ambient-protection-blocker,branch feat/local-sso-operational-release. operational_packet owns local SSO commissioning/trust; agent_runtime owns scoped in-memory session handling; adapters owns schema3 packet authority binding; review owns schema2 plan binding; chat_permissions retires both operational OIDC adapters; chat_readiness owns administrator-only change-set operations. Each writer has an isolated worktree/branch/index and root integrates serially. Existing legacy IAM roles are not modified; no AWS mutation or deployment is authorised by implementation.

## PR33 quality repair â€”29 October2026

Q33: root owns the AgentCore runtime-ARN regression placement in `C:/Users/julia/ambient-pr33-quality-fix`, branch `fix/quality-platform-agent-test`, from PR33 head `0c2ee127d337ebc0676350442ee283d9bddd08ed`. Acceptance: the default unittest suite does not import platform SDK dependencies; the whitespace/invalid-ARN cases execute in `checks/platform` with platform dependencies. No AWS, deployment, runtime invocation or merge is authorised. Local receipt: focused platform test passed 3 cases; default discovery found 0 old agent-management tests. Full default suite is blocked locally by existing Windows path/encoding assumptions; exact-head Linux CI remains required.
