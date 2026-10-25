# Implementation plan and progress

Owner: project maintainer · Updated: 25 October 2026

This is the current progress ledger. [The ingestion plan](AMBIENT_INGESTION_PLAN.md) defines work packages and go/no-go criteria; DESIGN owns application contracts, ADRs own decisions and QUALITY owns checks. The maintained application is locally owned. AWS source attribution belongs in UPSTREAM.md and historical receipts.

## Current position

PRs #17–21 are merged; the reviewed source is `13294734439fc819a00139eec5cbfe10f8911721`. Commissioning is paused after the failed rehearsals and application-stack deletion described below. The authorised local work is failure-reporting repair in `scripts/sandbox_delivery.py` and both delivery adapters, followed by the documented Linux gates. Read-only AWS diagnostics are authorised; IAM changes, bootstrap updates, deployment and destruction require a refreshed concrete plan and separate explicit approval. Merge history and earlier checks do not accept a changed candidate.

| ID | Work | Current state / next gate |
| --- | --- | --- |
| F01–F04 | Engineering rules, locked build and knowledge validation | Implemented; fresh common quality gate required for each candidate |
| F05 | Reviewer/protection configuration | Files exist; required-review/check enforcement and target GitLab mappings unverified |
| F06 | UBS | Scanner findings retained; source-specific dispositions in reviews/ubs-maintained.md, no clean-security claim |
| A01–A02 | Source ingestion and mocked reproduction | G5 accepted and merged in PR #5; original 134-file provenance remains verifiable |
| R01 | Maintained application architecture | Merged in PR #6; one installed src/ambient_cell implementation with root deployment, infrastructure and frontend owners |
| R02 | Audit and concrete defect remediation | Owner-selected text-inspection example replaces calculator/dependency; import receipt validation retained. Fresh replacement tests/scan and exact-head CI govern acceptance |
| R03 | Repository/documentation consolidation | Directory inventory completed; one duplicate logo removed with staging repaired; one maintained operations runbook, no duplicate current runtime |
| D01 | Graphical documentation and blueprint | Published base exists; new diagram expansion is structurally checked but changed-candidate browser review remains open |
| A04 | Lambda knowledge curation | Draft ingestion complete in one OKF Lambda comparison page; KQ01 processed, primary-source qualifications retained, no runtime selection |
| A03 | Graphify evaluation | Optional, queued; must demonstrate value against direct search |
| K01 | Hosted Kiro feasibility | Next application gate after current closure; entitlement/authentication, plan stop/continue, required tools, isolated concurrency and recovery need separate evidence |
| K02 / U01 | Durable engineering and Kanban | Planned after feasibility; claims, aggregate budgets, handovers, cancellation fencing and integration require implementation and tests |
| G01 / G02 | Delivery adapters | Planned; native Git plus selected GitHub/GitLab adapter, scoped credentials and exact-revision publication contracts |
| U02 | A2UI handover prototype | Queued; one clarification form inside existing Jobs UI, using a pinned compatible protocol/React renderer and approved catalogue. Depends on current maintenance closure and a schema/action mapping review; no frontend rewrite or live model required for mocked acceptance |
| G6 / M01 | Live reproduction and corporate interaction | Outside current mocked scope; authorised environment and verified identity/network integration required |

## Required close-out sequence

1. Verify the combined candidate with common quality, installed runtime and documentation-site checks; compare scan inputs/findings rather than totals alone.
2. Independent reviewer checks the fixed source, regression evidence, reduced file duplication and factual boundaries. Publish one reviewed candidate to the existing pull request and inspect its exact-head CI.
3. Inspect the changed blueprint through a regular HTTP preview/deployment. The current browser cannot reach the local preview and rejects data-document previews; do not claim that this check passed.
4. Close only the evidenced gates. Keep live AWS/Kiro/GitLab, protection enforcement and general security certification separate. Continue K01 preparation without claiming that mocked execution proves hosted feasibility.

## Required escalations

- Protection settings and target GitLab membership/runner/registry mappings remain unverified.
- Original project-code licensing and private vulnerability-reporting arrangements remain owner decisions; imported MIT-0 notice stays retained.
- A regular HTTP route is needed for the changed blueprint's final browser acceptance. No browser restriction is bypassed.

## Active execution

The earlier audit/remediation candidate was based on merged main70a21a1. SR01 reconciled current status; UBS01 verified the expanded inventory; CAL01/CLI01 fixed actual defects; DIR01 confirmed maintained directory ownership and the duplicate logo; RUN01 moved operational knowledge into the current runbook; OKF01 ingested the supplied Lambda commentary and KQ01 reference in one sourced synthesis. Assignments used separate worktrees; root integrates serially. The read-only reviewer identified complex-number and error-diagnostic gaps, which now have regressions and fixes. No source symbol or scanner rule was renamed to hide a finding. Current commissioning assignments use separate worktrees, branches and indexes with serial root integration; [WORK_PACKAGES](WORK_PACKAGES.md) owns assignment and receipt details.

## Verification record

Runtime safety follow-up: strict signal controls, visible inactive provisioning/reconciliation, storage-outage propagation and consistent signal admission; pre-invocation queue marker; bounded conversation/log writes; request-correlated privacy-conscious diagnostics; SNS-backed alarms; explicit retained-data mode and bounded helper logs. Source/contract/synthesis changes require fresh combined CI; this is a new maintenance candidate, not a rewritten historical refactor sign-off. Live AWS monitoring/recovery, standalone-chat execution fencing, paginated message storage and concurrent notification reconciliation remain open production gates.

Personal sandbox rehearsal review: the existing runbook now owns the proposed infrastructure-only deploy/test/destroy sequence and the exact GitHub-to-CDK role policy for account619827396949/us-east-1. US$5 is a planning allowance within the owner's US$25 monthly budget, not a cap or a measured bill. No AWS role has been changed and no resources provisioned by this preparation. The execution policy/application-role boundary, pinned CDK CLI, synthesized IAM/deletion inventory and explicit live authorisation remain blocking gates. Model/runtime tests are excluded from this first rehearsal.

Personal AWS commissioning: the owner reports sandbox access, us-east-1, a $25 monthly budget alert, the GitHub OIDC provider, an environment-restricted role and environment variables configured. PR #10 adds only a manual STS identity probe; federation has not yet run. Its initial Quality failure required owning development documentation; Documentation failed because the Pages composite used an internal unpinned action. The candidate documents the probe and packages the same Pages tar through the pinned uploader, retaining SHA enforcement. Deployment permissions, CDK bootstrap, provisioning and cost acceptance remain separate gates.

PR #8 is merged as f6674d8. Its final head efb00f2 passed Quality40162647929, mocked reproduction40162647907 and Documentation40162647917. [The existing maintained review](reviews/maintained-refactor.md#consolidated-audit-and-deployment-checks) links the evidence and limits. Current replacement counts are68 tooling,194 platform,13 infrastructure,46 agent and14 Floci tests;71 scanned files retain11 critical-labelled comparisons,16 reviewed warnings and277 informational findings. The agent image actually builds and responds on /ping with networking disabled. This is not live AWS provisioning.

The published blueprint’s desktop expansion and keyboard restoration were observed at1363px after merge. Compact/print checks remain open. Historical calculator/refactor counts stay in dated source-specific reviews rather than being repeated as current progress.

## Ambient ingestion execution

PR #5 merged the local reproduction baseline. Final head83059e1 passed Quality40149416374 and mocked reproduction40149416424. Its independent reproduction accepted G5; G6 remains unexecuted. These results remain tied to the original ingestion candidate.

## Maintained architecture execution — phase R

PR #6 merged at6428483. The historical review and immutable receipt retain independent source reproduction, installed-package checks, runtime/Floci/frontend evidence and network-disabled image smoke. The maintained code has one owner; the earlier subtree exists in Git history only. The refactor's structural completion does not establish the later Kiro/Step Functions design or waive current audit findings.

### Phase R delivery evidence

See [the maintained review](reviews/maintained-refactor.md), [historical receipt](evidence/maintained-refactor.json), [UBS dispositions](reviews/ubs-maintained.md) and [layout review](reviews/rc31a-layout.md). Historical claims are preserved rather than rewritten as current-main acceptance.

Owner update: replace the calculator example with bounded text inspection; remove its code, policy suite and SimpleEval dependency. Prior calculator verification remains historical, not replacement acceptance.

Replacement evidence supersedes the earlier calculator counts:68 tooling,194 platform,13 infrastructure,46 agent and14 Floci tests; installed cold imports and site/package checks pass. The fresh scan retains11 critical-labelled comparisons,16 reviewed warnings and277 informational findings. New changes still require their own current-head CI.

## Queued A2UI prototype

First scope: render one job clarification form from a validated declarative payload and submit through the existing authenticated handover API. Keep navigation, identity, persisted job state and approval authority application-owned. Define an approved component/action catalogue, bounded payloads and a pinned renderer/protocol pair before implementation. The agent supplies task content; it cannot supply executable code, arbitrary navigation or its own authority.

Go/no-go: schema/unknown-component rejection; tenant/user/job/revision checks at submission; stale and duplicate actions handled deterministically; refresh/reconnect restores recorded state; conventional form fallback remains usable; keyboard/accessibility and normal HTTP browser review pass. Use scripted agent payloads and mocked APIs. Skills may later select the handover procedure; this spike does not add a skill loader, change orchestration or grant mutation permissions.

Primary references checked25 October 2026: https://a2ui.org/reference/renderers/ and https://a2ui.org/concepts/actions/. Current docs list a maintained React renderer; client validation is not server-side data or authority validation. This entry queues an evaluation, not an adopted runtime dependency.


### Runtime safety candidate evidence —25 October2026

Fresh installed suites:244 platform,22 infrastructure and46 agent tests passed; the68 tooling tests and full quality/package gate passed. Core domain/job-worker branch coverage is91.86%, above the85% floor. The new46-module wheel installs outside the checkout and the SDK-denied cold-entrypoint probe passes. All17 native Floci contracts passed, including conditional invocation fencing, bounded append overflow and signal repair by existing ID. Five emulator-only remaining-time warnings come from the mock Lambda context; the agent suite retains a third-party Pydantic deprecation warning.

Fresh72-file UBS source inventory matches the candidate:10 critical-labelled public comparisons,14 dispositioned warnings and289 informational observations. The existing UBS review records source-bound hashes and detector-site inspection; no zero-security finding claim. Documentation-site generation/inventory/link checks pass. GitHub CI, human review and live acceptance remain separate; no resources have been deployed by this work.

Final retention review also covers each CloudFormation-created Cognito user, not just the user pool. The retained/sandbox synthesis modes and all22 infrastructure tests pass after this correction; the refreshed72-file scan retains the same disposition counts.


PR13 follow-up addresses the three reproduced review failures: state-preserving configuration edits, owner/revision-conditioned activation that cannot resurrect a deleted row, and separate UTF-8 content/metadata accounting. Regression acceptance uses real emulator final state for both creation/update races and accented/emoji/control-character boundary checks. Fresh candidate CI is required before merge; the earlier green result does not accept this changed candidate.

Three-fix candidate:247 platform and21 Floci tests pass, including configuration-only activation, concurrent deletion in creation/update, stale provisioning revision, valid Unicode/control content and independent metadata limits. The22 infrastructure,46 agent and68 tooling tests, installed-package/cold-import, coverage, quality and docs-site checks also pass. Fresh scan counts remain72files/10critical-labelled/14warnings/289info; current remote CI is required before merge.

Deployment smoke follow-up: shared read-only HTTP harness and optional GitHub/GitLab manual jobs prepared locally. Separate smoke role required; deploy/destroy authority remains a review gate. Target GitLab CI Lint/OIDC, live smoke, authenticated session and deployed revision binding remain open. No AWS resources or IAM permissions changed.

Local smoke candidate verification: 78 tooling tests passed (10 deployment smoke tests), full Ruff lint, module size, architecture, knowledge freshness and YAML parsing passed. Two independent read-only agents reviewed security/acceptance and provider parity; reported blockers were corrected and re-reviewed. Actual missing-profile SDK initialisation reproduced a failed JSON report without AWS calls. Provider schema validation and remote CI are not yet evidence for this candidate.

Manual sandbox delivery follow-up: prepare/deploy/destroy commands and both provider adapters now prepared for first-creation rehearsal. Candidate adds sealed assembly/source binding, no-model inline denies, separate environments/roles and partial cleanup. Live activation remains blocked on bootstrap/CloudFormation execution policy review, delegated DeleteStack separation, provider approvals/trust and an exact reviewed assembly digest. No deployment, bootstrap or IAM mutation performed by this implementation.

Local delivery verification:92 tooling tests (including14 delivery tests) and33 infrastructure synthesis tests pass; pinned CDK2.1146.1 plus real locked frontend preparation and assembly verification succeed with dummy credentials/AWS SDK endpoint restricted to loopback. Exact resource-scoped cdk-nag exceptions now derive from owning constructs, fixing amb-sandbox synthesis without broadening wildcard coverage. Two independent agents reviewed corrections. Full lint/format, size, architecture and YAML parsing pass. UBS74 files/11 critical-labelled/25 warnings/332 info are reviewed in reviews/ubs-maintained.md. Live deployment and provider CI acceptance remain open.

Target account and caller/delegated role identities now come from provider variables, with missing/wrong-account configuration rejected. Workflow literals have been removed at the user's request; templates and receipts still identify the actual target at execution.

Preparation findings follow-up: frontend router/Vite/source-map patches and moderate-or-higher audit gates implemented; deprecated CDK PITR, Lambda log-retention and stack-dependency APIs replaced; strong cross-stack references explicit; ineffective default-certificate minimum TLS setting removed with its limitation retained. Assembly verification now binds configured delegated roles to sealed manifest roles. Remaining priorities: live bootstrap/execution-policy inventory and review; strict viewer TLS/domain decision; WAF/geographic policy; initial-bundle performance. No bootstrap/deploy/destroy or AWS IAM changes performed.

Local remediation evidence:93 tooling tests and37 infrastructure tests pass. Locked frontend audit reports zero known findings; formatting/lint/build and Chat/Jobs/Signals browser flows pass. Real integrated pinned-CLI preparation succeeds with dummy AWS credentials/loopback endpoint: all deprecation/cross-reference/ineffective-TLS warnings removed, three unchanged WAF/geo warnings remain. Integrated build metadata and all four browser scripts pass after commit, with clean tracked frontend source. UBS74files/11 critical-labelled/27 reviewed warnings/332 info; see maintained scanner review. This is not live IAM or deployment acceptance.

Bootstrap preparation: pinned CLI standard template and official AWS regional provider schemas obtained publicly; offline generator produces a custom trust/deletion-restricted review template and handler-permission inventory with ready_to_apply=false. Execution-policy scoping and mandatory boundary implementation are completed by B01 below; live validation/commissioning remain open. Rechecked AWS sample head equals import pin; no update to ingest or custom least-privilege bootstrap to reuse. No authenticated AWS mutation performed.

Bootstrap review candidate verification:93 tooling and45 infrastructure tests pass, including8 review-generator tests. Real pinned standard-template and official regional archive (1860 schemas) generate an explicitly unapproved packet for43 resource types, with352 handler actions requiring property/resource scoping and three metadata/custom types needing separate treatment. Independent security review corrected direct-deletion separation wording and schema-review flags. UBS75files/12 critical-labelled/33 reviewed warnings/335 info; raw artifact hashes retained in the maintained scanner review. No bootstrap performed.

B01 execution-boundary work package: root owns integration, boundary attachment and assembly/provider gates in feat/sandbox-execution-boundary. execution_policy_builder owns only infrastructure/bootstrap_policies.py and its tests in isolated ambient-bootstrap-policy / feat/bootstrap-policy. Acceptance: finite scoped execution policies within managed-policy limits; mandatory exact-boundary CreateRole; constrained PassRole; immutable boundary; every synthesized app/helper role bounded; malformed/missing configuration fails before AWS. Independent reviewers remain read-only. No AWS provisioning or IAM changes authorised by this work package.

B01 integrated implementation: scoped finite execution policies and immutable application boundary are embedded in the bootstrap candidate; all roles use a dedicated boundary-derived IAM path. Preparation rejects missing/mismatched boundary/path and emits the shared bootstrap review/validation artifact on both providers. A read-only PowerShell validator checks hashes/account/empty namespace, all IAM policies and the exact CF template, leaving approved=false. Implementation is complete subject to final current-candidate checks; PowerShell target execution, Access Analyzer findings, live bootstrap/provider permissions and explicit authorisation remain acceptance gates, not unfinished code. No AWS mutation performed.

B01 final local verification:97 tooling tests and70 infrastructure tests pass. Ruff lint/format, module-size, architecture, knowledge freshness and staged documentation guards pass. The source-matched UBS scan covers76 files with12 critical-labelled public comparisons,35 reviewed warnings and351 informational observations; maintained dispositions retain report/inventory hashes. Independent agents reviewed permission scoping, commissioning boundaries and GitLab parity. Full committed-source preparation remains a delivery check; authenticated AWS validation, PowerShell execution and provider deployment remain explicitly unverified.


B02 live rehearsal: run40220709381 passed assembly/source/role verification and OIDC, published the base template, then failed creating its change set because the CloudFormation execution role lacked ssm:GetParameters on the CDK bootstrap-version parameter. The generator now grants only GetParameter/GetParameters on that exact ARN, with a regression check. Application execution was not reached; an incomplete stack/change-set record and the uploaded asset may remain. Live operator cleanup/status inspection and updating the reviewed bootstrap policy are required before a fresh source-bound preparation/deployment. Do not retry blindly or grant broad SSM/admin access.


B03 rehearsal run40222806599 passed assembly/OIDC and bootstrap SSM resolution; base change-set execution failed attaching the Cognito authenticated role. CloudTrail requestc75dda9a-3409-4049-a781-1a223651621a confirms the expected execution caller/role ARN but omits parameters/context; operator simulation with PassedToService=cognito-identity.amazonaws.com returned allowed. A condition mismatch is unproven. Candidate adds a dedicated role-pattern-scoped Cognito PassRole exception without that condition, retaining service conditions elsewhere. Requires explicit human review of this limited expansion, new bootstrap validation/update and live retry. Inspect rollback/residual role state before deletion or repeating empty-namespace validation; do not relax namespace checks.


B04 live rehearsal run40228447357 completed the base stack, establishing live Cognito attachment success with B03, then the MultiAgent stack failed publishing its AWS CLI helper layer. Actual generated name ambsandboxUserInterfaceDeploymentAwsCliLayer56F4FE1B lacked the policy amb-sandbox- prefix. The frontend owner now names that layer explicitly within the existing grant; no execution policy or boundary expansion. Cancelled resources are rollback effects, not independent failures. Fresh CI/preparation/assembly approval and operator inspection of platform rollback/residual resources are required before retry; the successful base stack then required explicit cleanup. Its later deletion is recorded in the consolidated checkpoint below; the first-creation-only workflow still rejects existing application stacks.


B05 run40230658430 completed the base but failed API Gateway account logging setup. Operator evidence confirms standard logging managed policy and correct service trust. CloudTrail20:27:08Z proves successful API Gateway BackplaneAssumeRoleSession, then logs:CreateLogGroup on /aws/apigateway/welcome denied because no permissions boundary allowed it. Candidate adds only that exact creation grant, restricted to the dedicated API logging-role principal pattern. This is a boundary-policy change requiring fresh reviewed bootstrap validation/update, not a repeat of B04 layer naming. The later consolidated checkpoint records application-stack deletion; preserve CDKToolkit. Welcome log-group lifecycle/residual inventory is separate; this grant does not authorise event writes or deletion.


## Consolidated commissioning checkpoint —25 October 2026

The owner supplied this completed permissions/helper/failure-reporting review from a Windows checkout whose `review/commissioning-consolidated` documentation was staged but uncommitted and unpushed. These findings are reconciled here and in the runbook; they are not assumed to exist in remote history or presented as fresh Linux AWS observations.

Source `13294734439fc819a00139eec5cbfe10f8911721`, successful preparation `40234261456`, sealed assembly SHA256 `d440ca185376ef1b248401cb133f9a40c1c09eb49395b10000f9a8b3dbc6ec50`. The actual assembly has 10 base and 236 platform resources, with 13 roles total: one Cognito authenticated role, nine application Lambda roles, two helper Lambda roles (S3AutoDeleteObjects and BucketDeployment), and one API logging role. No LogRetention helper exists. The API logging role and API account resource retain; the service-created welcome group has a separate residual lifecycle.

Read-only AWS observations (25 October 2026): the Linux refresh at 21:54:48 UTC confirmed the stack statuses/times, both exact role boundaries and API Gateway trust, attached managed policy and inline deny policy name, absent API Gateway logging-role references across all 17 enabled regions with no read errors, absent welcome-group prefix in us-east-1, and boundary default v1. Additional Linux reads confirmed both inline policies explicitly deny `bedrock:*` and `bedrock-agentcore:*` on `Resource: "*"`, and both instance-profile membership lists were empty. These reads are not exhaustive external-consumer certification. The earlier review supplied the broader residual searches, bootstrap storage and full policy/template comparison; those were not repeated in this refresh. Profile configuration already existed with us-east-1 and STS confirmed account 619827396949; no credentials were changed.

| Resource / scope | Observation and limit |
| --- | --- |
| `amb-sandbox-MultiAgent` | DELETE_COMPLETE at 21:15:32.510 UTC |
| `amb-sandbox` | DELETE_COMPLETE at 21:15:53.476 UTC |
| `CDKToolkit` | UPDATE_COMPLETE, last updated 19:51:27.022 UTC; preserve it |
| Dedicated IAM namespace | Two retained API logging roles under `/ambient-sandbox/ed02965619cde618/`: `amb-sandbox-MultiAgent-ambsandboxMultiAgentAPICloud-HBZsf56xddNT` and `amb-sandbox-MultiAgent-ambsandboxMultiAgentAPICloud-Mty07fEWTz06` |
| Retained-role controls | `get-role` confirmed `ambient-sandbox-application-boundary` on both. Both trust API Gateway, attach AmazonAPIGatewayPushToCloudWatchLogs and retain the inline no-agent deny |
| API account dependencies | Logging-role references absent across all 17 enabled regions; `/aws/apigateway/welcome` absent in us-east-1. Refresh before any cleanup |
| Application residual search | No matching active target-region resources; not all-region/account-wide cleanup certification |
| Bootstrap storage | S3 retained 10 object versions totalling 24,102,307 bytes; ECR empty. Costs were not measured |

PR #21 is prepared but not applied. The deployed CDKToolkit template differs from the preparation packet only in `SandboxApplicationBoundary`; the live boundary default remains v1. The sole proposed addition is `logs:CreateLogGroup` on `arn:aws:logs:us-east-1:619827396949:log-group:/aws/apigateway/welcome`, constrained to the dedicated-path API logging-role principal pattern. The execution role's three attached default policy documents exactly matched the preparation packet and it had no inline policies. No additional required permission expansion was demonstrated. The original CloudTrail denial at 20:27:08 UTC explicitly identifies the missing boundary allow, request ID `a7bf1c2a-2381-4b39-9a33-bce47ec673e3`.

The unmodified namespace validator correctly rejects the retained roles. Direct Access Analyzer checks of five policy documents reported no errors, security warnings or warnings, with only two REDUNDANT_RESOURCE suggestions. CloudFormation accepted the 35,435-byte bootstrap template. These separate diagnostics do not establish a full validator pass or approval. The runbook owns the [remaining approval sequence](RUNBOOK.md#bootstrap-and-boundary-commissioning); do not bypass the namespace gate or change namespace to evade cleanup.

The supplied independent verification passed all 81 infrastructure tests, including 28 bootstrap tests, on locked Python 3.11.14; exact assembly/file hashes, assets, boundaries, manifest roles and packet hashes were verified. Documentation, staged knowledge, lint, format, size and architecture checks passed locally. Native Windows tooling and generated-site checks exposed path/newline/symlink limitations. The owner confirms all further work runs on Linux: run the documented Linux gates without adding Windows portability remediation. These results belong to the reviewed source, not the reporting repair; no new source candidate has remote CI or live acceptance.

The local failure-reporting candidate now retains sanitized phase/checkpoints, UTC times, source/assembly identity, stack/change-set IDs, last observed state and bounded diagnostics in the existing operation JSON. Focused regressions cover preparation failures before IDs are captured, create/delete failure, timeout, failed diagnostic reads and adapter sign-in failure after successful verification. Preserve the original failure and visibly incomplete unknown outcomes; never retain credentials, request bodies, response URLs or arbitrary raw provider exception text. Review any additional diagnostic read permissions separately; reporting does not authorise wider provisioning. A changed source requires a new preparation/digest after merge. Model/runtime denies, tracing-off configuration and existing budget/test limits remain unchanged.


Linux reporting verification: integrated code candidate `5d81a17c5e06873aabba141da76d2e3073ac894d` passed `make check` (112 tooling tests, lint/format, size, architecture, documentation/knowledge, packaging and pinned scanner), and the generated-site build/inventory/local-link gate. Independent fixed-candidate review passed34 focused reporting/adapter tests and parsed both YAML adapters with no blocking findings. Linux installed runtime checks passed247 platform,81 infrastructure and46 agent tests,91.86% core branch coverage and SDK-denied cold imports; those runtime sources are unchanged. Scanner findings remain retained/dispositioned in the existing [UBS review](reviews/ubs-maintained.md):77 files/12 critical-labelled/36 warnings/358 info, not a clean-security claim. See [work packages](WORK_PACKAGES.md) for isolated assignments and integration receipts. No source was pushed, no PR was merged and no AWS resource or IAM policy was changed. Remote CI, provider execution, new source-bound preparation and each cloud approval remain open.


### Approved retained-role cleanup —25 October 2026, 23:11 UTC

The owner explicitly authorised checking safety and deleting only the two retained roles named in the checkpoint above. Fresh reads at23:10:25 UTC confirmed account619827396949, the exact role IDs/path/trust/boundaries/policies, no instance-profile memberships, no API Gateway logging-role references across all17 enabled regions, and no welcome group in us-east-1. CloudFormation resource inventories linked each role to a DELETE_SKIPPED resource in its DELETE_COMPLETE platform stack; no active application stack was found.

After rechecking both role identities and attachments, cleanup detached only AmazonAPIGatewayPushToCloudWatchLogs, removed only each role's ambient-rehearsal-no-agent-execution inline policy, and deleted the two exact roles at23:10:47–48 UTC. At23:11:00 UTC, get-role returned NoSuchEntity for both and paginated list-roles confirmed `/ambient-sandbox/ed02965619cde618/` empty. CDKToolkit remains UPDATE_COMPLETE with unchanged19:51:27.022 UTC update time; the shared boundary policy remains defaultv1. No boundary policy, toolkit, application stack, asset or other role was modified. The bounded local receipt is `dist/verification/retained-role-cleanup.json` (ignored). This closes only the approved role cleanup: the full unmodified validator has not been rerun, PR21 remains unapplied, and bootstrap update/deployment/destruction still require their separate approvals. No account-wide cleanup or cost certification is claimed.


### Approved PR21 boundary-only bootstrap update —25 October 2026

The owner explicitly authorised validating the corrected packet, creating an UPDATE change set with all current parameters preserved, and executing only the sole in-place SandboxApplicationBoundary modification. Downloaded sandbox-bootstrap-review from successful preparation40234261456 at reviewed source13294734439fc819a00139eec5cbfe10f8911721; all11 packet hashes and assembly-review digestd440ca185376ef1b248401cb133f9a40c1c09eb49395b10000f9a8b3dbc6ec50 matched. Template SHA256 is `8c75858175050204196400eb8e5094bd08af074f2b4ff65700f586c1b793a31d`. The unmodified packet validator ran successfully on Linux with checksum-verified portable PowerShell7.6.9: namespace empty, all five IAM documents validated, CloudFormation template accepted, only the two previously reviewed REDUNDANT_RESOURCE suggestions. No errors/security warnings/warnings; validator approved=false remains distinct from the owner's explicit execution approval.

Change set `ambient-boundary-pr21-20261025T231700Z` (ID suffix `2c9544ba-3d85-4114-835a-948b5361ebed`) used UsePreviousValue for all12 existing parameters on the original CDKToolkit stack. Inspection and independent read-only review confirmed one Modify of SandboxApplicationBoundary, Replacement=False, PolicyDocument RequiresRecreation=Never, Static/DirectModification. The full change-set template fetched separately matched the packet exactly; this avoided relying on CloudFormation's truncated AfterValue. Its only policy addition is ApiGatewayWelcomeValidation: logs:CreateLogGroup on the exact welcome ARN, restricted by ArnLike to the dedicated-path API logging-role principal pattern. No prior statement was changed or removed.

Executed at23:17:44 UTC; CDKToolkit reached UPDATE_COMPLETE at23:18:06.497 UTC. Verification at23:19:21 UTC found live boundary defaultv2 exactly equal to the reviewed JSON document (canonical sorted compact SHA256 `c266e6210a6a6a8c3820e0bd6ebedbc8bcce2904aec97b7e5ebf632e77e21a9e`). All12 parameter values,15 physical resource IDs, stack tags/outputs, three other managed policy versions/documents, and five bootstrap roles' identities/trust/boundaries/attached/inline policies matched the pre-update snapshot. Only CDKToolkit and SandboxApplicationBoundary had events in this operation. AWS reordered the parameter array; comparison by parameter key confirmed values unchanged. The namespace remains empty and no active application stack exists. Ignored evidence is retained in dist/pr21-bootstrap-review and dist/verification/bootstrap-update-*.json.

PR21's reviewed boundary change is now applied. No application was deployed, no approval variables were set, and no asset cleanup or other policy change was performed. New source-bound preparation, assembly approval and application deployment/acceptance/teardown remain separate gates; this successful bootstrap update does not approve an application assembly or establish live API logging success.
