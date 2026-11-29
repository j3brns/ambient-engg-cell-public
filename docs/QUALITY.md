# Quality verification

The offline plan-review browser contract checks failed or malformed plan loads, both decisions, stale revision rejection with draft retention, denied reviewer, and conventional fallback. It confirms the submitted decision and revision ignore agent-supplied action and revision fields. The simulated endpoint exercises the UI contract. A production endpoint still needs authenticated authorization, durable conditional persistence and dispatch acceptance.

The A2UI producer contract scripts an interrupted runtime reply, checks persisted surface and stale revision rejection, and verifies cleanup after continuation. The opt-in browser contract renders the same fixture through the Jobs detail response, reloads it and verifies invalid payload fallback.

[AGENTS.md](../AGENTS.md) owns agent policy; this file owns verification. [DEVELOPMENT.md](DEVELOPMENT.md) owns setup and commands; [CODING_STANDARDS.md](CODING_STANDARDS.md) owns code expectations.

## Required checks

Worker admission fence tests cover two physical SQS IDs for one admission, same-ID checkpoint recovery, absent and obsolete receipts, invalid explicit fence versions, and a receipt replacement between binding and owner claim. They also cover concurrent same-ID completion after a checkpoint miss so a stale delivery cannot overwrite a known outcome. A transaction request test checks that marked conversation initialization, append and checkpoint progress share the current admission and message binding guard. The producer continues to omit the fence marker.

Clarification admission tests exercise multibyte text at the conversation limit, one byte over it, and an unpaired surrogate. Rejected requests leave the revision unclaimed and perform no conversation append or queue send.

The K01 offline failure evidence test uses synthetic Kiro V3 stdout and an observed process result. The classifier validates terminal `runError` payloads against the [documented Kiro V3 error record](https://kiro.dev/docs/cli/headless/#error-records), including a nullable session ID, string stage and message, and optional bounded classification identifiers. An unfamiliar string stage remains valid. Malformed payloads and records after a terminal error return invalid-stream evidence when the exit status is zero. Confirmed interruption and nonzero process exits still take precedence. Tests also verify invalid JSON Lines and missing terminal evidence. The classifier does not infer an undocumented event type or accept a successful turn. Run `python -m unittest discover -s tests -p test_kiro_failure_evidence.py` for focused checks.

Jobs clarification admission tests cover the exact DynamoDB condition on user, interrupted status, pending action and revision. They verify that the human turn uses the identifiers returned by the atomic write even after a stale read, that a lost claim returns HTTP 409 before conversation or queue effects, and that a cached trace response can be replayed. These are offline adapter checks and do not establish live queue delivery or recovery.

Delivery fault injection covers a failed conversation append, a lost pre-send receipt acknowledgement, an uncertain SQS send, and a late acknowledgement conditional conflict. The request sends only after the pre-send receipt update returns, retains the accepted response after a successful SQS send, and limits subsequent receipt writes to the original owner, admission ID and phase. Mocked checks cover worker observation before sender acknowledgement, an obsolete or missing receipt, legacy messages, and observation failure during normal execution. Live receipt reads and delivery reconciliation remain unverified.

The full-history regression exercises the bounded DynamoDB append failure and verifies that recovery is written only for the matching busy admission. Emulator contracts reject clarification with one slot remaining or with a full history containing the same response. They verify unchanged history, a claimed receipt, stale-revision rejection and an empty queue. With two slots, the repeated response and the worker reply fill the remaining capacity. Before worker dispatch the contract attempts a direct append as the owner, which returns HTTP 409 and leaves the reply slot available. The inline browser regression downloads the full 16-turn history, checks exact message order and text, and confirms the draft stays in the composer.

The browser contracts exercise HTTP 422 in the Jobs response dialog and inline chat. They check the recovery guidance, editable draft retention and blocked resubmission. The dialog fixture would return HTTP 409 on a second request, so the test detects automatic retry masking the capacity rejection.

The Floci Jobs delivery contract observes an actual queued message before the sender writes its acknowledgement. It verifies that both receipt fields and worker-owned status survive the late write, then verifies that stale receipt writes leave a newer admission intact.

| Gate | Evidence | Limit |
| --- | --- | --- |
| Ruff lint and format | Actual maintained Python under src, scripts, infrastructure, agent, checks, contracts and tooling tests | Semantic correctness still needs review |
| Size and dependencies | At most 500 lines per Python/TS/TSX module; standard-library-only domain; no platform/framework-agent cross-imports | Syntax checks do not prove runtime authority |
| Native frontend | Pinned Prettier, ESLint, TypeScript/Vite build and mocked browser contracts | No live identity or backend proof |
| Runtime contracts | Installed package; separate platform, infrastructure and agent pytest processes; domain/recovery negative tests; coverage reports | Scripted external services do not prove model behaviour |
| Packaging | Wheel/sdist; all maintained modules and MIT-0 notice; fresh installation outside checkout; cold Lambda/agent imports with SDK HTTP denied; generated agent-source tests | Image construction and imports do not establish AWS deployment |
| Floci | Pinned image and real SDK/storage/queue contracts; scripted AgentCore; restricted SDK egress | No managed event wiring, IAM enforcement or exactly-once claim |
| Documentation and OKF | Staged/committed owning-document updates, local targets, profile and deterministic graph freshness | Mechanical validity does not prove factual accuracy |
| UBS | Real non-empty maintained-source inventory, pinned scanner and matching totals; retained raw findings and independent disposition | Heuristic results are neither a vulnerability verdict nor a clean-code attestation |

`make check` runs the common engineering gate, including installed-wheel proof and UBS. `make runtime-check`, `make frontend-check` and `make contract-check` run the application gates. GitHub and GitLab wire the same commands; target GitLab execution remains unverified. Coverage is measured for the runtime; the new pure policy and job orchestration have both an 85% statement/branch-inclusive floor and a separately checked 85% branch-only floor. Critical ownership, retry and uncertainty branches also require explicit scenarios, regardless of the percentage.

Pre-commit runs the staged documentation and OKF guards, unit tests, module size and dependency checks through the locked development environment. Hooks can run from an ordinary shell with `uv` on PATH, without first activating a virtual environment. Ruff uses its separately pinned hook environment.

UBS now recursively scans src, scripts, infrastructure and Python agent deployment tooling, rather than the former six-file scaffold scope. It excludes tests, the TypeScript frontend and optional analyzers explicitly. ESLint owns native frontend lint. Source inventory hashes, raw scanner JSON/logs and finding dispositions are retained; accepted execution with reported findings must never be described as a clean scan. Review every critical finding and material warning; do not suppress findings to obtain green output.

## Acceptance and evidence

Floci verifies that missing, changed and differently serialized artifact bytes leave the approval intent unconsumed. The exact approved bytes can still materialize one pending record afterwards. Matching digests with malformed or out-of-policy structured plans leave the intent unconsumed and create no work.

Pinned Floci verifies that approval records one exact-revision dispatch intent alongside the decision. Request changes, stale requests and replays cannot create or replace it. Concurrent decisions leave an intent only when approval wins.

The offline consumer Floci contracts verify atomic readback of a pending work item and matching plan receipt. They inject state mismatches, a conflicting work row, concurrent consumers and a lost acknowledgement after the real transaction commits. Replaying the intent never writes a second work row or changes its receipt. These checks cover stored identity and do not validate executable artifact bytes or establish dispatch to a live target.

The offline plan-decision contracts use the real boto3 DynamoDB adapter against pinned Floci. They cover both outcomes, fresh-session receipt readback, rejection of unknown plans, stale revision or digest, an ineligible reviewer, invalid decision input, and one winner under concurrent writes. The seeded eligible reviewer stands in for an authenticated caller. These checks provide no production identity or dispatch evidence.

Pre-commit docs/knowledge checks inspect the index; unstaged prose cannot satisfy a staged source change. CI checks project first-parent commits against their first parents, including merges, without imposing this project's rules on inherited upstream history. Real Git regressions cover these cases. Regenerate the knowledge graph after curated edits and verify both working and staged versions.

The original 134-file import is verified historically, with retained notices; current runtime code is not an untouched upstream snapshot and has no special lint exemption. Historical G5 evidence belongs to PR #5. Phase R requires its own fixed-candidate receipts, independent clean reproduction and current CI. A merge or old green badge cannot substitute for these checks.

Review contract, implementation and verification separately. Test failures, missing checks and stale evidence prevent acceptance. [The plan](AMBIENT_INGESTION_PLAN.md#phase-r--maintained-application-architecture) owns phase R closure; [the ledger](IMPLEMENTATION_PLAN.md) owns progress. Scanner dispositions belong to linked reviews, not duplicated agent rules. Rule edits still require the independent >=18/20 rubric and behavioural evidence described in [the rule review](reviews/agent-rule-quality.md).

No live AWS calls or Kiro execution are authorised in this phase. The SDK import guard exposed an inherited STS lookup during signal-module import; the owner was repaired to compose services lazily and resolve identity only for permission work. Failures remain errors rather than guessed account IDs. Signal creation still persists its row before external notification configuration, as in the accepted baseline; this refactor adds no transactional outbox or rollback guarantee.

## Published documentation checks

`make docs-site` validates the generated publication inventory and essential page/assets after a locked clean Zensical build. Publication uses an explicit canonical-document selection, excluding handovers and raw sessions. Browser review separately checks readable layout, local navigation, the cinematic carousel, pause, reduced-motion static rendering and media failure fallback. Static output checks cannot prove visual quality, accessibility completeness or a provider deployment; retain those limitations with the candidate evidence.

## UBS-driven input and diagnostic remediation

The import verifier rejects missing, malformed or incorrectly shaped receipts, invalid full commit identifiers and unavailable commits with contextual nonzero diagnostics before import inventory. A missing receipt may be bootstrapped only through explicit `--write`; licence verification precedes success output and receipt creation. Real CLI/temporary-filesystem regressions exercise these failure paths and the original historical import check remains required.

The example text-inspection tool must cover exact/over-limit input, empty text, Unicode byte counts, newline semantics, invalid types/Unicode, configured Tool invocation and both cold-import orders. The SDK-denied installed-entrypoint probe imports the replacement module rather than the retired example. Code-shaped input remains text and must cause no filesystem effects. Check the installed package and rescan after tool replacement; old calculator test counts and dispositions do not accept the replacement. The calculator-specific suite and SimpleEval dependency are removed rather than preserved as unused scaffolding.

The operations runbook is published from its canonical docs/RUNBOOK.md owner. Site staging derives the logo from docs/img/logo.svg; no second authored logo copy is maintained. Site inventory and local-link checks must pass after either mapping changes.


## Runtime remediation acceptance

Regression checks reject string/integer/null automatic-execution flags before storage, classify non-object signal requests as400, preserve failed provisioning as inactive pending state, permit repair by the existing signalId and expose listing outages. Notification failures must reach callers; a stale GSI result must not activate a pending record. Real local-SDK Floci scenarios verify the disabled-to-active reconciliation writes rather than only inspecting mocks.

Queue tests distinguish a known result from an unknown invocation: fail marker writes before runtime contact, block repeat invocation after transport/result-write failure, reuse saved results and retain conditional ownership. The emulator verifies the marker's conditional create and bounded conversation writes. Every append path uses the same count/UTF-8 guard; direct API capacity responses are actionable. Test log capacity separately from other DynamoDB ValidationException failures, and ensure malformed queue content is absent from captured logs.

Synthesis checks cover both partition renderings and retained-data mode: S3 expiration/incomplete-upload rules; all six tables' PITR, TTL where applicable and deletion protection/policies; Cognito retention; helper log groups with explicit retention; nine log-error filters and 30 alarm actions. Normal sandbox deletion stays available; production retention does not mean legal erasure or completed restore testing. Live alert delivery, recovery/restore, cost, expiry timing, IAM enforcement and AgentCore effects remain separate gates. Rebuild/install the actual candidate package before the final runtime/coverage checks; retain fresh UBS inputs and review changed findings without suppressions.

The retention regression inspects AWS::Cognito::UserPoolUser resources individually in both retained and disposable synthesis modes. It must fail if the pool is retained but its CloudFormation-managed users still have Delete policies. Pool-level protection is insufficient evidence for account-data retention.


Three post-review regressions require behavioural coverage: an enabled signal remains enabled after a configuration-only edit; deletion during creation/update notification work cannot resurrect a partial record or return success; valid accented/emoji content inside the UTF-8 budget is accepted. Real Floci state checks cover the first two, including absent records after the race. Content escaping must not consume the separate metadata budget; oversized metadata still fails. Preserve the earlier failing counterexamples rather than relying on the previous green suite.

Deployment harness tooling tests exercise authenticated success, explicit session skips, public API rejection, SPA asset fallback, endpoint validation and malformed JSON without AWS calls. The same script is wired to optional manual GitHub/GitLab smoke entry points. Local tests do not establish target CI schema support, live IAM, Cognito or AWS acceptance.

Delivery verification covers assembly digest/source mismatch, file additions, external/symlink asset rejection, no-model role denies, existing-stack refusal, deletion order, partial provisioning, repeat cleanup and failure before base deletion. Synthesis includes rehearsal mode and verifies inline denies on every application/helper role in both templates. Local checks and YAML parsing are provisional; provider schema validation, selected CDK live interfaces, actual IAM enforcement, deletion waits and residual billing remain separate acceptance.

Sandbox preparation exposed stale stack-name-specific cdk-nag resource IDs. Exceptions now derive exact logical IDs from the owning constructs; the amb-sandbox rehearsal fixture verifies the renamed stack still has no unreviewed errors. This changes exception rendering, not IAM permissions.

Target account and caller/delegated role identities now come from provider variables, with missing/wrong-account configuration rejected. Workflow literals have been removed at the user's request; templates and receipts still identify the actual target at execution.

Preparation-warning remediation verifies nine explicit application log-group references, paths,14-day expiry and both deletion/replacement policies across normal/retained/rehearsal synthesis. A delegated-role mismatch regression fails assembly verification before AWS execution. Frontend router7 migration retains React18 and is verified with TypeScript/build, lint/format and mocked browser flows. The audit gate is shared across both providers and preparation. WAF/geographic decisions, default-certificate TLS and large bundle performance are explicit remaining boundaries, not suppressed findings.

Bootstrap review tests cover no administrator fallback, embedded size-bounded custom policies, exact same-account trust, disabled unused assume paths, direct stack-deletion denial, input immutability, target mismatch, duplicate schemas, missing/custom handler review and unpinned template rejection. The generated real packet uses AWS's public schema archive and pinned CLI template with no authenticated AWS requests. Handler permissions are a superset across configurable properties; their presence is not an approved resource-scoped execution policy. CloudFormation/IAM validation and effective boundary enforcement remain live acceptance gates.

Execution-boundary checks exercise all synthesized role paths/boundaries, missing/foreign/mismatched configuration, policy immutability and finite permissions, existing-role mutation guards, service/path-constrained PassRole, namespace separation and managed-policy size limits. Generated validation inputs are exactly the policies embedded in the template and are hashed. The validator command whitelist contains only STS identity, IAM role inventory, Access Analyzer policy validation and CloudFormation template validation; it cannot deploy or approve. A real subprocess module-CLI regression guards the provider command interface. Official service JSON checks covered284 finite Allow action names plus resource/condition support; this does not replace Access Analyzer or live provider acceptance.

Preparation credential-isolation regression verifies that inherited AWS keys/role/web-identity configuration cannot reach build/synthesis subprocesses; metadata/config providers are disabled. This is distinct from the live operator validator, which deliberately uses the human SSO profile for read-only AWS acceptance.


Bootstrap policy regression checks both singular and batch SSM reads against the exact bootstrap-version ARN, excludes wildcard grants for those reads and verifies application roles receive no corresponding SSM boundary grant. This follows the real change-set AccessDenied in deployment run40220709381, which syntax validation could not detect.


The Cognito PassRole regression matches the actual denied generated role ARN while rejecting other Lambda/helper, multi-agent, bootstrap, wrong-path and wrong-account role ARNs. It separately preserves the existing service-conditioned PassRole statement. A simulation with a manually supplied condition key does not reproduce a service request; CloudTrail here recorded no actual condition context. Live retry is required to establish whether the exception resolves the failure.


Four synthesis modes verify the BucketDeployment helper layer has the exact application-prefixed name, is within the Lambda name limit and, for the sandbox, matches the actual execution policy PublishLayerVersion resource scope. This guards a real naming mismatch seen in run40228447357; IAM syntax validation alone could not detect it.


The original creation-only welcome regression covered the first observed denial but missed subsequent API Gateway stream discovery. It is superseded by the group/stream contract regressions below; retain the historical B05 trace as evidence for v2, not complete validation acceptance.

Sandbox failure-reporting regressions now exercise retained offline preparation failures,
failed change-set preparation before reservation capture, terminal create/delete failures,
observation deadlines, failed diagnostic reads and unavailable receipt storage. Reports
persist UTC checkpoints, source/sealed-assembly identity and allowlisted CloudFormation
identifiers/states before effects; unknown final outcomes remain incomplete. Diagnostics
use immutable IDs once available and at most two existing describe APIs, without new
IAM grants. Raw provider reasons, subprocess output and exception messages are excluded.
A successful assembly verification writes a separate receipt and cannot replace a pending
operation result. Adapter receipt initialization/finalization also handles malformed
receipts without retaining their payload. These offline checks do not establish live
CloudFormation behavior, CI artifact retention or approval of another rehearsal.


Resumed reporting review additionally covers matching-identity receipts with unexpected top-level/nested provider fields: these reset to incomplete rather than preserving payloads. A valid bounded failed receipt retains its observations. Both CLI entry points catch initial storage failures; delivery finalisation failures after provider failure or success return nonzero safe summaries without chained exception text or false completion. These counterexamples were reproduced independently before repair.


Welcome-contract tests check all seven documented API Gateway logging actions including unchanged discovery, distinguish exact-group and contained-stream resources, reject unrelated group paths/principals and exclude delete/retention/subscription grants. CloudTrail proved CreateLogGroup succeeded under v2 then DescribeLogStreams was denied. Only those two actions were observed; further event/stream actions are a deliberate contract-based candidate for human review, not claimed trace evidence. Access Analyzer, a reviewed boundary-only change set and live retry are still required.


Powertools layer regressions require the exact failed external-account layer version to receive only GetLayerVersion in the CloudFormation execution policy, with no corresponding application-boundary grant. Negative cases reject another version, an unversioned ARN, another region/account, ARM architecture and unrelated layer name. The partition regression verifies that the appended statement preserves previous managed-policy contents and ordering. These offline checks do not establish live cross-account resource-policy permission or application deployment success.


Helper-log lifecycle regression checks the actual synthesized role and log-group graph in all four partition/retention/rehearsal modes: every real helper refers to a14-day CloudFormation group and embeds exactly one unconditional logs:CreateLogGroup deny at role creation. The denial covers every group ARN while leaving CreateLogStream/PutLogEvents undenied; application roles are excluded. The retained mode has only BucketDeployment; other fixtures have the two reviewed helpers. Existing provider statements and no-agent denies survive the public provider-policy composition API and repeated aspect visits. Comparison with the prior sealed template confirms no helper Allow grant changed. Existing AwsSolutionsChecks still runs with no new suppressions; it checks synthesized rules and does not observe delayed live log delivery or prove successful rollback cleanup. Current orphan removal and fresh live rollback acceptance remain separate from these offline regressions.


The sealed-assembly owner, scripts/sandbox_assembly.py, rejects positive or malformed
reserved concurrency, provisioned concurrency/scaling, and missing or enabled rehearsal
job controls during both sealing and verification. The named job-execution Lambda must
have integer-zero reserved concurrency, its SQS mappings must be explicitly disabled
and refer to the worker/queue, and its scheduler rule must be explicitly disabled and
reference the scheduler. Re-signed negative fixtures establish that policy rejection is
independent of hash integrity. Shared delivery validates these contracts before creating
any AWS client; a regression retains a failed preflight receipt and proves zero SDK or
CDK calls for an otherwise correctly sealed old positive-reservation artifact. Both
provider adapters keep the same module CLI. These offline checks add no AWS read grant,
do not raise quotas, and do not certify account capacity for non-rehearsal deployments.

Smoke modes: 16 offline regression tests cover basic acceptance with explicit authenticated skips, authenticated token requirements and complete acceptance, rejected tokens, public API access, malformed responses and preserved failure observations. Both CI adapters select basic mode; local tests do not establish live GitLab execution or a new deployed smoke result.


Operational AgentCore preparation has offline contracts for root-lock/hash-based ARM64 dependency packaging,deterministic ZIP modes and bounds,credential-free build subprocesses,exact model/guardrail/S3/log resources,service-constrained runtime trust and absence of inherited bootstrap deployment roles. The model output cap rejects boolean,string,nonpositive and excessive values; all four existing tools remain available. Runtime synthesis creates no duplicate service-owned log group and does not assert that retention or runtime calls succeeded. Python3.13/ARM64 wheel inspection and native compatibility checks are separate from the repository's locked Python3.11 tests; actual managed deployment,guardrail enforcement,log retention and authenticated application execution remain live gates.

Graph failure regression checks that returned output and structured execution-metric logs contain only the exception type,never arbitrary provider exception text. Native archive checks reject non-ARM64 ELF binaries as well as symlinks and host bytecode; target wheel installation remains frozen and hash-checked.


Operational assembly review is a separate offline seal, not permission to bypass the
infrastructure-only validator or execute an update. Regression tests bind the two
actual caller functions to distinct assembly-owned roles, exact caller/runtime grants,
all role boundaries/denies, both helper creation denies, unreserved execution, bounded
worker polling, scheduler targets and tracing-off. Correctly shaped but misdirected
policies/triggers, missing controls, capacity additions and external/symlink assets
fail before a review seal is written. Real operational synthesis is also reviewed.
The resulting ready_to_apply=false receipt binds source, file hashes and exact access
inputs; fresh physical caller/stack checks, persisted-work inspection and explicit
UPDATE change-set review remain live gates. No AWS call or mutation is made by this CLI.

Runtime source binding also rejects dirty copied root-package initialization and licence files. Runtime IAM tests bind artifact reads to the exact S3 version, keep log discovery regional, and reject oversized boundary documents before synthesis. These checks do not replace the live direct-code loader/retention/guardrail acceptance gate.


The separate AgentCore runtime stack now runs AwsSolutionsChecks for every synthesis. Its direct module CLI rejects unresolved CDK errors and warnings. Actual synthesis tests inspect the generated nag report: only eight exact IAM5 resource findings on the runtime role and matching boundary are suppressed. Suppression scope is limited to the runtime-name log prefix,selected signal-bucket objects,and Resource:* needed by regional DescribeLogGroups/namespace-constrained PutMetricData. Additional contract tests reject new wildcard-resource Allows,wider actions or weakened conditions that the Resource:* suppression alone could conceal; an unrelated role remains unsuppressed. No AgentCore service behavior,live guardrail enforcement or general security certification follows from this static gate.

Source binding rejects committed symlinks before copying inputs,so the archive's later symlink guard cannot be bypassed by following a link into unreviewed local content during source staging. The realGit regression covers a clean committed root-package initializer link outside its repository.

Package regressions also reject committed symlink ancestors before traversal. Dependency RECORD rows for deliberately excluded host launchers/bytecode are removed deterministically; unexpected missing-file references fail rather than being silently omitted. Two installs with different excluded launcher hashes must produce the same archive.

Operational approval verification recomputes the complete semantic review and file inventory without resealing or rewriting the original receipt; changed assets,source/inputs or digest fail. Bootstrap operational runtime/caller arguments must match the sealed operational descriptor,so a boundary for one runtime cannot be paired silently with an assembly for another.

Operational approval verification treats a supplied empty digest as an invalid verification request, never as permission to reseal. A real CLI regression changes an assembly after sealing, supplies an empty approval value, and requires nonzero exit with the original seal unchanged.
The runtime warning/error gate and its negative tests inspect serialized assembly metadata, the same diagnostics consumed by deployment tooling. This avoids the pinned JSII nested-interface conversion failure in combined infrastructure runs; missing/malformed diagnostic metadata fails closed, and unsuppressed warnings/errors remain failures. Existing Git/source-binding regressions run with bounded metadata subprocesses.


Operational adapter security tests reject operational CLI, role and environment
bindings in every checked-in GitHub/GitLab pipeline and verify that quality CI
requests no OIDC credentials. The operational deployment adapters are retired;
local SSO role-trust and approval checks have separate tests. Source inspection
does not prove live trust, GitHub settings or GitLab execution.

Operational release CLI tests reject empty/mismatched plan approval, changed plan files, duplicate JSON fields and wrong source identities before AWS use. Adapter setup/authentication failures retain sanitized incomplete operation reports; successful adapter finalization cannot invent application acceptance. Reporting extends the existing allowlisted owner for only the fixed operational stack names and release phases.

Plan-file verification independently checks each approved template hash and rejects symlinks before SDK construction. Paid runtime and authenticated application probes have distinct retained phases, so interruptions remain attributable without recording response bodies.

Explicitly requested feature checks must complete: failed checks or skipped requested paid acceptance produce a nonzero CLI result after sanitized evidence is persisted. Read-only verification prints separate infrastructure/feature/full-application acceptance flags; unrequested paid/authenticated checks never become fabricated passes.

The GitLab-only operational artifact transport and its obsolete tests were removed
with the operational jobs. Local transaction/resume tests continue to own retained
state, source/digest validation and unknown-outcome handling.

Concurrent local release attempts acquire a nonblocking process lock before creating the operation receipt. A regression proves a rejected second attempt cannot overwrite the active receipt; separate hosts/providers still require a single active operator.
Release-packet regressions use injected read-only client fixtures and isolated files/Git
indexes. They reject packet/source/stage mismatches, artifact tampering, extra inputs,
ancestor/file symlinks, unknown credential/config fields, non-ready or wrong runtimes,
S3 version/checksum mismatch and base-stack changes. Runtime ZIP inventories bind their
contained files to package review metadata. Config validation runs without AWS or CDK
imports; immutable inputs are distinct from post-prepare plan/report output. These tests
do not establish live IAM read access, service availability or approval of a release.

Release packet regression checks also reject malformed authorization snapshots even
when their file is present, exclude deleted historical stack resources, and bind
the READY DEFAULT endpoint name, ARN and both versions to the selected runtime.
Operational live-state verification captures hashed IAM authorization snapshots, including role IDs, trust, boundaries, attachments, inline documents and managed-policy default versions. Read-only preflight rejects physical identity or authorization drift and recognizes only approved literal IAM statement transitions; unresolved policy restructuring fails closed. Runtime verification reads exact code version, role/boundary, environment, lifecycle and READY DEFAULT endpoint version. Application checks read function bindings, reserved capacity, every mapping page, exact queue, scheduler state and targets. Focused SDK-double regressions cover hidden second-page mappings, role/policy drift, incomplete pagination, changed runtime configuration and exact boundary-update acceptance. These tests do not establish live provider permissions or production acceptance. Additional verification reads require separately reviewed read authority; no provisioning grant is added.

Release integration tests cover exact per-stack capability sets, rejection of
macros/nested stacks, bounded pagination, and ordering of attributed recovery,
live preflight and execution. Final verification calls the live authorization,
runtime and trigger owner in addition to checking full CloudFormation templates.

Release-hook tests reuse setup fixtures without inheriting or rediscovering the underlying transaction tests; combined counts describe distinct discovered test cases rather than duplicated inherited executions.

Release receipts bind packet/plan digests before AWS client construction and preserve those identities through adapter authentication failure. Failure handling performs bounded existing CloudFormation diagnostic reads without replacing the original error; stack and change-set IDs are persisted before waiting. Regression tests cover unavailable diagnostics and authentication checkpoints. Packet source Git reads have30-second deadlines, matching the CLI/build owners.

Direct SDK publisher tests cover sealed-source hashes, conditional writes with
durable intent, pinned-version recovery, legacy ZIP content equivalence, archive
path rejection, mismatched existing bytes, latest-version drift and exact
CloudFormation execution-role/parameter preservation. The planning path has no
CDK deploy subprocess or STS role assumption. These mock tests do not establish
live publishing authority or CloudFormation acceptance.
Runtime code encryption tests cover unchanged AES256 permissions, exact regional
AWS-managed S3 key discovery, default-disabled bucket keys, and Decrypt restricted
to S3, the account and the object encryption context (bucket context with bucket
keys). Preparation rejects key or object-encryption drift before sealing inputs.
Operational commissioning policy tests evaluate effective action/resource/condition
matches, including wrong accounts/resources, missing conditional-write headers,
CloudFormation role/name bindings, absence of all IAM mutation grants and explicit
mutation/assumption denies, exact PassRole services, read-only admin IAM/stack
inventory, workload identity scope, encryption context and wildcard disclosures.
Tests also evaluate the existing source-owned CDK executor policies: admin/runtime/CI
role and managed-policy mutations remain explicitly denied even with an added
identity Allow, while required application inline updates remain boundary-bound. All four
policies are checked against the 6144-character managed-policy ceiling with the
observed AWS-managed policy metadata inventory. Offline matching tests do not
replace IAM Access Analyzer, CloudFormation review or live permissions evidence.
Apply receipt regressions check access to published ZIP/template metadata, reject
unrelated objects/accounts and retain the absence of publication, role-assumption
and all routine IAM mutation authority. Size tests use the observed scheduler and
KMS key identities; the compact Lambda metadata scope is tested as read-only.

Commissioning tests bind exact GitHub provider/audience/two-environment trust per action,main-only branch requests and reviewer settings without manufacturing artifact approvals. Packet verification rejects source/hash/file tampering and keeps operational email configuration private to generated artifacts. Actual CDK synthesis proves exactly four roles/four managed boundaries and identical inline/boundary documents,with no workload/bootstrap/provider resources. Policy tests inspect effective grants,scope limits,conditional publication and excluded plan/apply powers; static checks do not prove live OIDC or CloudFormation execution.

Encryption regressions exercise AWS-managed S3 default/alias key discovery,
wrong object key or bucket-key settings, and bucket drift blocking publishing
and apply before writes. Legacy AES256 application ZIP reuse remains covered
alongside strict encryption verification for newly uploaded objects and runtime
code. These tests use injected clients and do not change AWS encryption settings.

The publisher regression includes the CDK stack-template file alongside ZIP and
JSON assets. Only the exact packet-bound platform template is excluded from CDK
asset uploads, after its sealed hash is checked; the versioned operational
template prefix owns that upload. Other JSON/file assets remain selected, and
a changed template fails validation even though its duplicate upload is skipped.

The commissioning packet retains both the emitted assembly and a canonical compact template within CloudFormation's direct validation size bound, so IAM review does not require uploading a template first.
Change-set condition regressions cover both name and immutable ARN inputs, reject
other name prefixes and reject foreign account/region, nested and base-stack execution.

Administrator-ceiling regression checks synthesize all eleven commissioning
resources and verify runtime role/boundary equality, constrained service trust,
retention and exact service-linked-role service binding. Runtime assemblies contain
one runtime and no IAM resources. Stable artifact reads cover versioned ZIPs in
`operational-runtime/`; KMS context uses that prefix, or the reviewed bucket context
with bucket keys, while IAM/STS/AgentCore administration stays explicitly denied.

Release packet schema3 retires mutable-IAM and GitHub/OIDC-mode runtime packets. Its exact authority object binds local-sso mode and the source SSO role ARN/RoleId to committed commissioning settings; changing those values or resealing an older-mode packet cannot pass verification. Both stages require a stable admin commissioning snapshot, captured fixed-role and service-linked-role identities, and exact runtime trust and shared identity/boundary managed-policy document matching the frozen-scope factory, with no inline runtime policies. Tests reject omitted admin/SLR prerequisites, old schema, IAM-owned runtime stacks, changed model/guardrail/signal/encryption scope, role or boundary drift, and altered admin-review decisions even when packet/file digests are recomputed. Existing source ZIP, content-addressed key, S3 version/checksum/encryption and base-stack invariants remain enforced. These are offline packet checks; live authorization and admin execution require separate acceptance.

Runtime plans also bind the complete API-only MMDSv2 update configuration to the reviewed CloudFormation template and packet. Transaction tests persist intent before UpdateAgentRuntime,reject changed runtime/configuration identities,never replay an unknown acknowledgement,and reconcile an already observed update. Synthesis,plan,live and application-preparation checks require explicit platform V1 and reject omission/V2 drift; live checks also require `requireMMDSV2=true` plus the exact reviewed code,role,environment,lifecycle,network,protocol and READY DEFAULT endpoint. These checks establish configuration state,not successful invocation or model behavior.
Endpoint readback accepts an omitted `targetVersion` only when the endpoint is
READY and its `liveVersion` matches the runtime; an explicitly different target
remains a failure. Tests cover both representations.
Application plans accept only conditional Lambda-permission replacements caused by
the function ARN and the CDK bucket deployment change caused solely by sealed
frontend source keys. Other conditional replacements, additions, deletions and
recreation-requiring changes remain rejected.
Dynamic API-method integrations and inline policy documents are accepted only
when a changed reviewed Lambda function is their recorded CloudFormation cause.

Failed-runtime recovery tests bind the historical packet and executed plan,
reject any non-terminal or physically retained runtime resource and any AgentCore
runtime/workload/log residual, and require the exact versioned ZIP checksum and
encryption to remain present. They prove delete intent precedes the one exact
stack deletion, an unknown acknowledgement is not replayed, and successful
cleanup preserves the asset. These are mocked transaction contracts; the operator
must still refresh live residuals and approve the concrete stack ID.
Administrator-ceiling regressions reject runtime-owned IAM, routine Toolkit or
commissioning targets, managed-policy deltas and caller boundary changes. A
bootstrap candidate mismatch blocks planning before asset publication. Live tests
verify external runtime-role authorization against the administrator snapshot;
service-linked roles and legal single-statement IAM documents are captured too.
These offline tests establish source behavior, not live commissioning acceptance.

Executor-ceiling tests reject altered source policy documents, added inline
policies, changed attachments, unexpected role boundaries and expanded trust.
They complement full live-versus-packet default-version comparison; they do not
approve changing the existing bootstrap executor to make a routine release pass.
other name prefixes and reject foreign account/region, nested, base, toolkit and admin-stack execution.


Fresh admin snapshots must also match all four source-generated action profiles and exact local SSO principal trust policies. Regressions alter both captured IAM and the corresponding CloudFormation policy to add iam:* or remove explicit denies, and replace trust with a foreign principal; every action is rejected. Template-only changes, missing identity attachments and exact role/policy property drift are also rejected. The expected profiles come from committed operational-commissioning.json and the existing permission/trust factories, not from the captured snapshot itself.

The action-policy template comparison includes CDK's explicit empty
`Description`; changed, missing or additional managed-policy properties fail.
This keeps live snapshot validation aligned with the exact synthesized template
without ignoring a field that could later carry unreviewed content.

Commissioning updates bind an approved historical creation packet and plan to a
fresh current-source packet. Tests constrain the delta and CloudFormation change
set to the apply boundary document, reject replacements or other resource
changes, and require the full live IAM fingerprint and role identities to remain
stable between plan and execution. Post-apply verification accepts only the new
apply document while requiring every unrelated managed-policy version to remain
unchanged.
The update preflight accepts a stable `CREATE_COMPLETE` or `UPDATE_COMPLETE`
stack and rejects rollback or in-progress states.
Subsequent updates bind the preceding approved update review and its exact plan,
then compare the live IAM state to that previously reviewed template.

Administrator IAM synthesis checks require each of the five roles to attach its
ceiling as both its sole managed identity policy and permissions boundary, without
an inline duplicate. The eleven-resource template must fit the 51,200-byte direct
CloudFormation template limit; runtime IAM and service-role retention is unchanged.

Admin handoff tests reject old mutable-IAM commissioning schemas and export only source-bound,administrator-required boundary proposals with preserved parameters and routine-execution prohibition. The command performs no AWS calls. Live ceiling/source-drift and direct/indirect IAM escape tests remain separate from template synthesis.

The admin commissioning packet schema is now3 and describes11IAMresources; old mutable-ceiling and OIDC proposals are explicitly rejected. Stable policies are reused as both role identity grants and permission boundaries,avoiding duplicated documents.

Local-authority regressions reject prior OIDC packet/plan schemas, changed source or target RoleIds, unapproved plans, configured endpoint overrides and administrator fallback. Administrator-operation tests cover boundary-only scope, plan-without-execution, cross-authority reuse and lost execution acknowledgements without replay. Actual CDK synthesis is revalidated against source policy/trust factories, so a self-consistent edited packet cannot grant extra IAM authority.

Local SSO commissioning tests reject wrong-account/root principals, ambiguous
RoleIds, replacement roles and prior OIDC packet schemas. Actual synthesis keeps
eleven IAM resources and exact `sts:AssumeRole` trust for all four bounded action
roles, with no federated principal. The local authority artifact proposes no
repository environment changes and does not grant packet or plan approval.

Local authority regressions reject prior OIDC trust even when added consistently to both the captured role and its CloudFormation template, changed SSO RoleId/ARN, extra authority fields and older packet schemas. A non-local authority mode fails preparation before any cloud reads. Existing privilege-tampering regressions still exercise all four policies; packet authority metadata does not itself establish a current authenticated session or deployment approval.

Local SSO operational plans use schema2 and copy the packet schema3 authority descriptor, including the exact source role ARN and RoleId. Planning and cached-plan reuse compare this descriptor with the source-owned authority before cloud reads; apply and verification repeat the same check. Focused regressions reject legacy schemas, absent/extra authority fields, another mode, and replaced source identities without changing retained plans or issuing cloud calls. Approval digests remain bound to the resulting immutable plan; credentials are never part of the descriptor.
Local-session tests cover rejected approvals before AWS, source-role replacement,
wrong source/target accounts or identities, missing/expired temporary credentials,
exact action-role assumption and absence of ambient-session fallback. They verify
that endpoint overrides are disabled before client creation and that provider
failures leave incomplete reports without secrets. The dependency regression keeps
Botocore's CRT login provider in the locked platform extra. These use SDK doubles; live
SSO login, role assumption and protected-cloud acceptance remain separate gates.

Apply-ceiling regressions cover the Runtime handler's permission-only capacity
provider dependency and the exact runtime-identity service-linked-role creation
grant. They reject a missing or foreign service name, another account or AgentCore
service role, other IAM create actions, other action profiles and another Region.
Runtime creation and capacity passing additionally reject direct calls or another
forwarding service, stack name or logical ID. `CalledViaFirst` exists only on a
forward-access request, so only the reviewed CloudFormation path has the required
global and request-tag condition context.
The policy remains both the identity grant and permissions boundary, so an
unrelated identity policy cannot add an IAM create action outside that ceiling.
Pinned canonical hashes prove Prepare, Plan and Verify remain byte-for-byte at
their previously reviewed documents; this repair changes only Apply authorization.

The Pages build publishes canonical Draw.io sources alongside the exported architecture SVGs. The generated-site link check verifies the diagrams and source downloads referenced by the start and design pages.
