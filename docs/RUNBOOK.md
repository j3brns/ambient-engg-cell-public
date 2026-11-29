# Ambient application runbook

This runbook owns operational guidance for the maintained Ambient application. Historical source attribution is recorded in UPSTREAM.md and the coverage note below.

The maintained application is `src/ambient_cell`, with root `frontend/`, `infrastructure/` and `agent/` deployment assets. These are required application components, not import remnants. [UPSTREAM.md](../UPSTREAM.md) maps ownership and preserves the licence. [The ledger](IMPLEMENTATION_PLAN.md) owns verification status. The ledger records limited live infrastructure rehearsals and their failures alongside mocked/emulated evidence. Successful end-to-end deployment acceptance, actual AgentCore CLI compatibility, model invocation and AWS wiring remain separate live gates.

For the current release workflow, start with [repository-managed operational features](#repository-managed-operational-features), which uses local SSO and bounded action roles. The personal sandbox draft below records an earlier rehearsal plan.

## Prepare a deployment

Work from the repository root. Use [Development](DEVELOPMENT.md) for locked setup, local verification and Floci; use [Quality](QUALITY.md) for acceptance. Do not replace the root manifest/lock with the retired `backend/requirements.txt` or an independently maintained agent manifest.

For an authorised deployment, record the candidate commit, account, region, selected CDK/AgentCore CLI versions, resource owner, cost limits and cleanup plan. The scripts require AWS CLI credentials and a reviewed npm-distributed `@aws/agentcore` CLI. The exact external CLI interface remains live-unverified: do not install `@latest` merely because the old README did. Check the resolved CLI path/version and its selected-version help before using deployment or deletion commands. A Python toolkit executable named `agentcore` is a different interface; do not uninstall an unrelated environment as a first troubleshooting step.

Create local configuration only if it does not already exist; review an existing configuration rather than overwriting it:

| Example | Local input | Configure |
| --- | --- | --- |
| `infrastructure/config.example.yml` | `infrastructure/config.yml` | Stack name, monitoring recipient, Cognito users and any approved additional agent regions |
| `agent/.env.example` | `agent/.env` | `AWS_ACCOUNT_ID`, `AWS_DEFAULT_REGION`, then `AGENT_S3_BUCKET_NAME` from the deployed platform output |
| `agent/config.example.yaml` | `agent/config.yaml` | Model, matching Bedrock region, guardrail ID/version, enabled tools, prompts and execution limits |

These local inputs are ignored by Git. Keep credentials out of committed files. Before invoking a model, verify both guardrail values are populated in the selected agent configuration. The implementation fails closed when they are absent, except for its explicit local-development opt-out; blank example values must be replaced before model invocation. Guardrail configuration is not proof that filtering or action authorisation works in a deployment.

## Deploy infrastructure and frontend

### Personal sandbox rehearsal — review draft

Prepared 25 October 2026 for account `619827396949`, region `us-east-1`, profile `ambient-sandbox`, repository `j3brns/ambient-engg-cell-public` and GitHub environment `ambient-sandbox`. This is a review proposal, not permission to provision or change IAM. The owner reports a successful GitHub STS identity probe. That proves federation to `ambient-github-deploy`, not deployment rights. Recheck the merged Node.js 24 action through a fresh manual run.

**First run:** deploy the frontend and platform infrastructure, exercise authentication and harmless authenticated API operations, then destroy both application stacks the same day. Reserve US$5 from the US$25 monthly budget. Aim for a two-hour test window, allowing additional time for CloudFront creation/deletion and recovery. The US$1–2 infrastructure-only figure is an unmeasured planning estimate, before tax and without relying on credits; US$5 is a working allowance, not an enforced cap. Check all account regions and retained resources afterwards. This allowance covers AWS infrastructure only.

Do not deploy/register an AgentCore runtime, invoke a model or guardrail, enable schedules/signals, upload user documents, enable WAF, add a custom domain, or create paid capacity commitments in this rehearsal. The CDK still creates a Bedrock guardrail and the one-minute scheduler rule; creating the configuration is different from invoking it. The scheduler will run while the stack exists, so verify the job registry is empty. Cognito uses the Plus tier, not a cost-free assumption. Existing security controls, including required TOTP, remain enabled.

Proposed local configuration (replace the email placeholder before synthesis; never commit the populated input):

```yaml
stack_name: amb-sandbox
cloudfront_cache_disable: true
enable_waf: false
monitoring:
  alert_email: YOUR_VERIFIED_EMAIL
  enable_cloudwatch_alerts: true
cognito:
  users:
    - YOUR_VERIFIED_EMAIL
```

#### Proposed deployment role

The actual sealed assembly from preparation `40234261456` has 10 base and 236 platform resources and 13 roles total: one Cognito authenticated role, nine application Lambda roles, two helper Lambda roles (S3AutoDeleteObjects and BucketDeployment), and one API logging role. No LogRetention helper exists; historical fixture counts are not evidence for retention-permission expansion. The [consolidated checkpoint](IMPLEMENTATION_PLAN.md#consolidated-commissioning-checkpoint-25-october-2026) owns source/digest and verification evidence.

| Access need | Created by | Operator action |
| --- | --- | --- |
| Your AWS console/CLI administration | Existing Identity Center ambient-admin assignment, outside application CDK | Reuse it; create no IAM user or access key |
| Application login | CDK Cognito user pool and one user per infrastructure/config.yml cognito.users email | Supply your real controlled email, complete invitation/password change and required TOTP after deployment; self-registration is disabled |
| Browser AWS identity | CDK Cognito identity pool and its authenticated IAM role | Created/attached automatically; unauthenticated identities disabled. The role trust is limited to this identity pool and authenticated sessions; no data-access grants are attached to this role by the inspected code |
| Backend and helper execution | CDK Lambda roles and API Gateway CloudWatch role | Created automatically by CloudFormation; do not manually pre-create them |
| GitHub deployment | Existing OIDC provider/ambient-github-deploy plus separately bootstrapped CDK roles | Review the proposal below; application CDK does not create them |
| Hosted agent execution | Separate reviewed AgentCore deployment, outside platform CDK | Defer until a later authorised agent test; no runtime role is needed for the first infrastructure-only rehearsal |

Application API methods use Cognito authorisation; the CDK does not provision application admin/viewer/operator groups or a role hierarchy. An application user is not an IAM administrator. Do not represent authentication, the authenticated IAM role, or a successful synthesis as proof of tenant isolation or business-level RBAC. Confirm the SNS subscription separately if you want alert emails; receiving a Cognito invitation does not confirm SNS.

The baseline task-execution role includes Bedrock model/agent invocation grants, and task/chat execution roles can invoke account/region-scoped AgentCore runtimes. An empty registry is a test setup, not an IAM prohibition. The no-model/no-runtime rehearsal therefore needs a reviewed application-role permissions boundary or equivalent enforcement before deployment. The execution-policy review below must retain this blocking condition; a boundary attached only to the CloudFormation execution role does not automatically bound the service roles it creates.

Keep the existing OIDC trust unchanged: audience `sts.amazonaws.com`, exact subject `repo:j3brns@145933556/ambient-engg-cell-public@1432605582:environment:ambient-sandbox`, with no wildcard subjects. The GitHub environment must allow main only, and the workflow must retain its main-only condition. Set short credential sessions (900 seconds for this rehearsal); leave the role maximum at 3600 seconds. No static AWS keys are required.

The bootstrap review packet emits deployment-caller-policy.json as the single policy owner for the initial deployment identity. It permits only the two exact standard deploy/file-publishing role assumptions, named-stack status reads and the bootstrap version parameter. Review it alongside the delegated policies before attachment; no role change is performed by preparation.

This policy delegates substantial authority through the CDK deploy role; its short resource list does not make effective permissions read-only or least privilege. The bootstrap deployment role can pass its CloudFormation execution role. The latter determines which resources can be created, changed or destroyed. The default bootstrap attaches AdministratorAccess to it: **do not use an unreviewed default bootstrap**. A deny on the initial GitHub role does not automatically follow a subsequent assumed-role session.

| Identity | Intended authority | Review gate |
| --- | --- | --- |
| Human `ambient-admin` | One-time policy/bootstrap setup, read-only verification and supervised cleanup through temporary SSO credentials | Confirm account/region; review every proposed IAM/bootstrap change; retain recovery access |
| `ambient-github-deploy` | Exact OIDC environment; assume the two named bootstrap roles; read listed stack status/version | Review JSON above and environment protection; no IAM administration or runtime deployment grants directly attached |
| CDK file-publishing role | Publish content-addressed file assets to this bootstrap bucket | Inspect generated bootstrap policy, encryption and trust; no cross-account trust |
| CDK deployment role | Submit reviewed CloudFormation changes and pass only its execution role | Review generated policy and restrict target application stacks where supported; use file assets, not image publishing |
| CloudFormation execution role | Provision/delete the resources in the reviewed templates | Final custom execution policy and a boundary for application roles must be reviewed before bootstrap; no AdministratorAccess shortcut |
| Application service roles | Only synthesized Lambda/API/logging/data permissions | Inspect every inline/managed policy and PassRole path; no changes to the OIDC, human or bootstrap identities |

The execution-policy review must cover S3, Lambda (including CDK custom resources), DynamoDB, SQS, EventBridge, SNS, API Gateway, CloudFront, Cognito user/identity pools, CloudWatch Logs, SSM parameters and Bedrock guardrail creation/deletion. IAM role/policy lifecycle and PassRole are needed for application service roles. Scope resource ARNs where supported; document the global/list/create actions that require `Resource: "*"`. CloudFront and IAM are global, so a blanket us-east-1 condition is not sufficient. Prevent application roles from acquiring broader IAM administration or model/runtime invocation authority through their inline policies; review the synthesized permissions and boundary together. Scoped execution-policy and boundary candidates are generated in the bootstrap review packet. Their AWS validation and human review remain commissioning gates; AccessDenied is not a reason to substitute AdministratorAccess.

AWS references: [bootstrap roles and naming](https://docs.aws.amazon.com/cdk/v2/guide/bootstrapping-env.html), [CDK security and delegated execution permissions](https://docs.aws.amazon.com/cdk/v2/guide/best-practices-security.html), [execution-policy selection](https://docs.aws.amazon.com/cdk/v2/guide/ref-cli-cmd-bootstrap.html), and [permissions boundaries](https://docs.aws.amazon.com/cdk/v2/guide/customize-permissions-boundaries.html).

#### Test sequence and evidence

Record the exact merged source commit, workflow run, operator, UTC start/stop times and stack/resource identifiers in the rehearsal result on the delivery PR. Keep tokens, passwords, MFA seeds and documents out of logs. Template/asset digests bind the reviewed deployment to its source; a generic green CI badge is insufficient.

| Step | Test/action | Pass condition and evidence |
| --- | --- | --- |
| 1. Preflight | Confirm STS account/role and region, budget alerts, fresh Node.js 24 identity probe; inventory existing CDKToolkit and application resources | Expected account and main revision; no resource-name collision or unrelated bootstrap adoption |
| 2. Offline build | Locked frontend build and installed infrastructure checks; pin and record a compatible CDK CLI version rather than npx latest | Existing quality/runtime/frontend gates pass; CLI identity/version recorded |
| 3. Synthesis and policy review | Use local config above; synthesize both stacks without live lookups; list resources, IAM grants, deletion policies and assets | No unexpected billable capacity, public data bucket, broad trust, model invocation grant change or unrelated resource. Review custom-resource roles and destructive deletion policies |
| 4. Bootstrap preparation | Review the exact generated bootstrap template, custom execution policy/boundary, trust and cost footprint | Operator approves the concrete IAM changes; GitHub cannot bootstrap or edit its own trust. No bootstrap occurs under this draft |
| 5. Change review | Produce and review diff/change set for amb-sandbox and amb-sandbox-MultiAgent; preserve templates and asset hashes | Only expected new resources. No replacement/deletion of an existing application. Normal stabilisation/rollback remains enabled |
| 6. Deploy | Explicitly authorised manual main workflow, pinned revision; base stack before dependent platform stack | Both stacks reach CREATE_COMPLETE/UPDATE_COMPLETE; capture outputs/events. Failure triggers investigation and cleanup, not broader grants |
| 7. Frontend/authentication | Open output URL; sign in with one test user, enrol required TOTP, sign out and retry a protected request | Correct frontend revision and HTTPS; successful authenticated session; unauthenticated API returns 401/403 and no data |
| 8. Harmless API checks | Read empty Agents/Jobs/Chats lists; refresh UI and inspect API/config routing and Lambda errors | Expected empty responses, no model/runtime invocation, no jobs/signals/schedules created; preserve redacted status/errors |
| 9. Destroy | Capture inventory, then delete amb-sandbox-MultiAgent before amb-sandbox under explicit cleanup approval | Both application stacks deleted; investigate DELETE_FAILED with exact resource IDs. Do not blindly empty unrelated buckets or retry uncertain effects |
| 10. Residual/cost check | Inspect logs, S3 versions/assets/access logs, ECR, SNS, rules, queues, Cognito, guardrails and any failed/retained resources; review billing after 24–48 hours | No unexplained active resource or timer; inventory retained bootstrap/IAM resources and expected ongoing storage; actual spend reported after billing catches up |

Steps 1–5 are preparation gates; no deployment starts until their unresolved items have concrete evidence and the owner approves provisioning. Deploy and destroy are separate manual actions. A timed reminder is not an automatic teardown guarantee. If cleanup fails, continue resource-specific diagnosis with the owner rather than claiming success because the workflow ended.

The bootstrap and OIDC resources can remain for later tests, but must be explicitly listed as retained: CDK bootstrap S3 assets/ECR storage may continue to cost money. Do not delete CDKToolkit if another stack depends on it. For a final full teardown, inventory its consumers, empty/version-clean only its identified disposable storage and remove it under separate approval; keep the human SSO access needed for recovery. The identity provider and IAM role alone have no resource-usage cost.

Stop before deployment for a wrong account/region, unexpected template resources, unresolved IAM escalation, missing cost inputs or failed required checks. Stop test traffic at the two-hour review point, unexpected jobs, model/runtime activity, rapid log growth or visible spend approaching the US$5 allowance. Billing is delayed and these are operating limits, not a hard financial cap. The operator decides safe cleanup if a resource is still provisioning.

Acceptance is successful deployment, observed auth/API checks, completed deletion and documented residuals/costs. It does not establish AgentCore hosting, tool execution, model quality, tenant isolation, Kiro, durable job delivery or production readiness. Those need separate scenarios and budgets.

This section prepares live-changing commands; it is not evidence they have been executed successfully.

Build the locked frontend and install the infrastructure extra from the repository root:

```bash
npm --prefix frontend ci
npm --prefix frontend run build
uv sync --locked --extra infrastructure --extra dev
```

Root `cdk.json` invokes `python -m infrastructure.app`, which reads `infrastructure/config.yml`. Review the account/region and proposed change with the approved CLI before deployment:

```bash
uv run --locked --extra infrastructure cdk diff --all
uv run --locked --extra infrastructure cdk deploy --all
```

CDK bootstrap, if required for that account/region, creates supporting resources and needs the same explicit deployment authorisation. Do not run a generic bootstrap against whichever account happens to be active. Offline CDK tests and source-asset checks are documented in [the infrastructure guide](../infrastructure/README.md); they do not require a deployed stack.

Retain the actual stack outputs with the deployment receipt:

| Output | Use |
| --- | --- |
| `UserInterfaceDomainName` | Browser entry point for the platform |
| `MultiAgentApiEndpoint`, `MultiAgentApiViaCloudFront` | API diagnostics and expected frontend route |
| `SignalUploadsBucketName` | The single bucket accepted for S3 signals and the agent's bucket scope |
| `AgentGuardrailId`, `AgentGuardrailVersion` | Agent model-call configuration |
| `AgentRegistryTableName`, `TaskRegistryTableName`, `ConversationStoreTableName` | Identify the actual deployed stores for investigation |
| `UserPoolId`, `CognitoUsers` | Identify authentication resources and intended users; these are base-stack outputs |

Use outputs rather than hard-coded sample names. The stack also creates other buckets, including access-log storage; similar names do not make them valid signal sources.

## Deploy and register the baseline agent

[The agent guide](../agent/README.md) owns installed startup, configuration resolution, image/source packaging and deployment interfaces. `python agent/build_source.py --output dist/agent-source` prepares a new local source artifact without AWS; the destination must not already exist. Do not hand-edit its generated packaging metadata or restore an executable upstream copy.

The live deployment entry point is `bash agent/deploy_agent.sh`, from the repository root. Its inspected script prepares a fresh artifact, selects or creates a sibling AgentCore CLI project, selects/creates and pins an execution role, syncs scoped policies and guardrail configuration, then invokes the CLI deploy/validation/status flow. Default project location is `../AmbientAgent` relative to the repository root, outside the source artifact. That directory and `dist/agent-sources/` are generated deployment state, not a second maintained runtime.

Before execution, review `bash agent/deploy_agent.sh --help`. Source-defined options include `--project-dir`, `--agent-name`, `--role-arn`, `--policies-only` and `--skip-guardrail-sync`. Policy-only mode still changes IAM; skipping guardrail sync does not authorise an unguarded deployment. Confirm the final configured guardrail values, runtime environment bucket scope, pinned role and actual runtime ARN instead of treating a script completion message as end-to-end acceptance.

Once a runtime is independently confirmed in the intended account/region:

1. Open the platform's actual CloudFront output and sign in through its Cognito flow. Complete the configured temporary-password/MFA setup if presented.
2. Open **Agents**, register a descriptive name, actual runtime ARN and description.
3. Verify the registered ARN uses a permitted account/region and correct runtime. Additional regions require explicit platform configuration; an ARN string alone does not grant invocation permission.
4. Run the authorised manual scenarios below, recording observations and failures against the deployed revision.

## Operational acceptance scenarios

These scenarios retain the useful upstream manual checks. Their expected outcomes are acceptance criteria, not claims of live reproduction.

| Scenario | Exercise | Check |
| --- | --- | --- |
| Job | Create a job with the registered agent and a harmless prompt; execute it | Observe recorded state and resulting conversation. A stuck or failed job is investigated, not manually declared complete |
| Standalone chat | Start a new conversation for that agent on Chat | Human and agent turns persist; response errors are visible; no job is required |
| Job continuation | Send a message from the job Chat tab, including an actual pending human question | The answer belongs to the intended job and a valid continuation; old/duplicate requests must not regress newer state |
| S3 signal | Enable a signal for the exact stack-owned bucket, with `documents/` and `.txt` filters; upload a harmless matching file through the approved upload route | A matching signal produces the intended job. A different bucket/filter must not trigger the same authorised work |
| Schedule | Configure an approved schedule and observe its due occurrence | One logical occurrence creates the expected job; verify recorded times and duplicate handling rather than inferring delivery from configuration |
| Human interruption | Ask the agent to request clarification | A durable pending question is recorded, the model loop stops, and the intended answer resumes work. The maintained `ask_human` tool uses direct-return termination; a question-looking string alone proves nothing |

Use [the emulated contracts](../contracts/ambient/README.md) and [platform checks](../checks/platform/README.md) for repeatable local failure/duplicate/recovery tests. Do not substitute these for deployed IAM, trigger wiring, networking or model-quality checks.

## Troubleshooting

| Symptom | Inspect before changing state |
| --- | --- |
| Agent deployment fails | Confirm intended AWS identity/account/region, selected CLI executable/version, generated project validation and deployment logs. Check the pinned execution role and deployer's permissions separately. The generated manifest derives instrumentation dependencies from root `[agent]`; do not recreate retired `agent/pyproject.toml` |
| Agent reports S3 access is unconfigured | Check the deployed runtime environment's `AGENT_S3_BUCKET_NAME` or `ALLOWED_S3_BUCKETS` against the platform output. The tool's in-process allowlist and IAM must both permit the operation; changing one does not fix the other. The deployment helper syncs these from local `.env`, subject to actual CLI verification |
| `GuardrailNotConfiguredError` | Check the selected configuration path, both guardrail values and region. Model/tools initialise lazily on first invocation; a responding HTTP health endpoint does not prove model readiness. Inspect any skipped/failed guardrail sync before retrying |
| Guardrail identifier/version does not exist | Compare model-call region with the region and exact version of the deployed guardrail; do not disable filtering to hide a mismatch |
| Job remains busy or fails | Correlate job/session/attempt with worker and runtime logs, queue/DLQ state, runtime ARN, permissions and known completion/checkpoint evidence. Do not blindly replay a potentially completed external effect or overwrite status to obtain a green UI |
| S3 signal does not fire | Check enabled state, exact signal-uploads bucket, prefix/suffix and processor logs. At the authorised live gate, inspect installed bucket notification configuration; a saved signal row does not prove notification installation succeeded |
| Browser CORS/API failure | Inspect the actual failing request, API/configuration route, auth state and deployed frontend revision. Compare stack outputs and CloudFront `/api` routing. Cache clearing cannot repair wrong configuration or permissions |
| Missing agent configuration outside checkout | Set `AMBIENT_AGENT_CONFIG` to the intended deployed file. An explicit missing path fails; importing an unrelated checkout is not a valid fix |

The local-development `ALLOW_UNGUARDED_AGENT=true` exception is documented by the agent implementation; it must not become a deployment recovery procedure. No runbook instruction grants production or other destination authority.

## Maintenance and evidence

Build changes from the root lock and rerun the owning checks before publication. Frontend/backend updates go through the reviewed infrastructure change; agent source/configuration/policy changes go through the selected agent deployment process. Record revisions and artefact identities for both, because deploying one does not imply the other changed.

Discover actual CloudWatch log groups and resource names from the deployed stack rather than copying the upstream sample's fixed `/aws/lambda/...` names. Agent CLI log commands, if used, must match the reviewed installed version and selected sibling project. Retain redacted job/event/attempt correlation, error category, timing and relevant receipts; do not copy secrets or full prompts into an incident record unnecessarily.

Before a migration from a running upstream sample, follow [the documented five-minute admission-cache drain](../UPSTREAM.md). No automatic live data migration is implemented. The current design has no general exactly-once effect guarantee, notification rollback or invocation lease; apply the recorded recovery contracts rather than inferring those features from a refactor.

## Storage lifecycle, logs and recovery

| Storage | Expiration/retention | Deletion/recovery boundary |
| --- | --- | --- |
| Uploaded signal files | S3 lifecycle30 days; unfinished multipart uploads aborted after1 day | No S3 versioning/backup is added; expiring objects can be permanently lost |
| Website/upload S3 access logs |90 days; unfinished uploads1 day | Retain bucket on teardown only when retain_data_on_delete is true |
| CloudFront access logs |7 days; unfinished uploads1 day | Same explicit deletion-policy switch |
| Live website assets | No age-based expiration; unfinished uploads1 day | Managed by reviewed frontend deployments, not an arbitrary data TTL |
| Application Lambda and CDK helper logs |14 days | Helper logs are explicitly bounded too; retained production groups still expire log events |
| API access logs |7 days | Retained on production stack deletion; event retention remains7 days |
| Conversations and chat metadata | ttl attribute,30 days from writes | TTL is asynchronous; legacy oversized sessions need export/rotation |
| Invocation/result recovery records | expiration attribute,17 days | Never redrive an old/uncertain invocation after this recovery window without operator reconciliation |
| Admission/event idempotency records | Existing per-operation expiration windows | Separate from durable invocation/result records; not a global exactly-once guarantee |
| Cognito pool and provisioned users | No automatic account expiry | retain_data_on_delete retains both pool and user resources; retaining only the pool would still permit CloudFormation to delete its users |
| Agent/job/signal registries | No automatic TTL | Active definitions are not silently expired; explicit owner deletion/archival remains required |
| All six DynamoDB tables | PITR enabled (AWS default recovery window35 days) | Restore must be rehearsed; TTL does not erase historical backups immediately |
| Queues/DLQs | Explicit SQS message-retention settings | Inspect actual queue attributes; retention expiry is not successful processing |

For a disposable sandbox leave retain_data_on_delete false and review destructive policies before cleanup. For production set true before deployment, review synthesized retained resources and deletion protection, and define the required backup/archival period with the data owner. Retention, backup, bounded item size and stack deletion are different controls. S3 lifecycle and DynamoDB TTL run asynchronously and are not hard deletion-time guarantees: see [S3 expiry](https://docs.aws.amazon.com/AmazonS3/latest/userguide/lifecycle-expire-general-considerations.html), [DynamoDB TTL](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/TTL.html) and [PITR](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/Point-in-time-recovery.html).

If signal creation returns503, retain its signalId. Inspect enabled, desiredEnabled and provisioningState, the exact bucket notification configuration and Lambda permission. Pending records are inactive; permission/notification errors are no longer swallowed. Repair the cause, then PUT the intended configuration/enabled flag on that same signalId or explicitly delete it. A lost acknowledgement can leave a completed operation, so inspect state before repeating. Concurrent S3 notification edits still need operator reconciliation; no automated outbox/reconciler is claimed.

For a queued execution marked "Execution outcome unknown; operator reconciliation required", inspect the job-result# and job-invocation# records, message/job/session IDs and remote effects. A marker without a result is not permission to replay. Leave it in place while diagnosing; do not blindly delete the marker, redrive the DLQ or create a replacement message. A saved result can resume downstream persistence without another invocation. If a new attempt is authorised after reconciliation, record the previous identity/outcome and the deliberate new message; the17-day marker is not a permanent audit ledger. Standalone chat has a different async contract and is not protected by the queue fence.

### Jobs clarification with uncertain queue delivery

A versioned clarification claims the exact pending job revision, saves the human turn when session and agent identifiers are available, and then sends to SQS. These are separate writes. HTTP 202 confirms SQS accepted the request. HTTP 409 means the submitted revision is unavailable and leaves any earlier attempt unresolved. HTTP 422 for a conversation without room for both the clarification and the reply means the clarification was never sent. Copy the draft, use Download history in the job's Chat tab to save the messages as JSON, then start a new session. The job shows an error and retains its matching `claimed` receipt. HTTP 500 or a lost response can leave a consumed handover with uncertain delivery.

1. Record the job ID, session ID, submitted revision, request time and available API request or trace ID. Inspect the job's current status, `requiresAction`, `updatedAt` and `executionOwner`. A busy status can precede the send, and `executionOwner` may still identify an earlier turn. Correlate worker and runtime logs and any confirmed message ID with this attempt. Inspect conversation state through authorised access and retain only necessary metadata in the incident record.
2. Read the latest `handoverDelivery` receipt consistently and match its revision to the request. After the request has ended, `claimed` means the send step was never reached, although the human turn may have been stored. `sending` leaves sender acknowledgement unresolved. The matching receipt's `observedMessageId`, when present, confirms the worker saw a queue message for that admission. `acknowledged` supplies the sender's SQS message ID for correlation. If acknowledgement persistence failed after send, check the correlated `Handover receipt acknowledgement failed` log for that message ID. Older jobs or superseded revisions may lack a matching receipt. An empty DLQ or missing worker evidence does not establish that SQS did not receive the request.
3. Keep the outcome unresolved until you can establish the relevant effects. If a message ID and saved worker result are confirmed, use the existing worker recovery procedure above. Leave status and checkpoints intact during diagnosis. Before authorising a new attempt, record evidence about the prior send, human turn and runtime effects. A replacement send gets a new message ID and bypasses the old message's checkpoint fence.

Conversation capacity is16 messages of up to16384 UTF-8 bytes each with at most1024bytes of message metadata; API409 means export/retain the required history and start a new session. Standalone-chat human writes and direct human conversation appends leave room for a reply. No generated text is truncated to manufacture success. Legacy records exceeding the bound need explicit migration; long-history pagination is still future work. Execution-log previews stop at100 entries, each at most1024 UTF-8 bytes. The metric/warning reports exhausted preview capacity; structured CloudWatch operation logs are separate from user-facing conversation content.

Alarms cover application errors, throttles, handled error log entries, job queue age above 600 seconds and nonempty DLQs. Confirm SNS email before testing. Correlate operation/job/message IDs with aws_request_id; diagnostic logs do not include complete request/queue bodies or untrusted exception text at the changed sites. Keep logs access-controlled; third-party SDK/agent telemetry still needs a separate privacy review. No successful test here proves alert delivery, production restore or live IAM behaviour.

## Cleanup

Cleanup is a separate authorised change. Inventory the base/multi-agent stacks, separate AgentCore CLI project/runtime, execution role/policies, generated artefacts and any manually provisioned resources first. Export or retain data/evidence required by the owner before removal.

The maintained CDK source sets `RemovalPolicy.DESTROY` on several tables, buckets, queues and logs. Destruction can therefore remove application data. CDK stack deletion does not by itself establish removal of the separately provisioned AgentCore runtime/project, IAM role or all external resources. Review the selected CLI's deletion contract and stack dependencies; do not repeat the upstream claim that `cdk destroy --all` removes every AWS resource. Check for retained/failed resources, ongoing charges and lost access after the approved cleanup.

### Helper-log residuals after rollback

Before another first-creation rehearsal, compare the sealed template's explicit log-group names with live groups even when CloudFormation records DELETE_COMPLETE. For each matching residual, inspect creation time, retention, stream event/ingestion times, the old stack's resource events and CloudTrail CreateLogGroup/DeleteLogGroup identities. Check current Lambda LoggingConfig references and any other known producer before proposing deletion. A zero storedBytes value does not establish an empty group; collect metadata without dumping log bodies, request payloads or credentials. Refresh after producer deletion and rollback settle, because late log delivery can recreate a group after the stack's deletion read.

Present the exact remaining stack IDs, orphan group names, role dependencies and affected data for cleanup approval. Delete only the approved resources, then re-read their absence and the dedicated namespace before retry. Preserve CDKToolkit, its assets, the account-level welcome group and unrelated resources unless separately approved. Do not rename the group/namespace or adopt an existing group to evade a failed preflight. The existing delivery workflow does not automatically inventory or delete these residuals; the runbook's operator check is still required.

cdk-nag is already enabled through AwsSolutionsChecks in infrastructure/app.py and the synthesis fixture; test_nag_has_no_unsuppressed_errors gates its findings. Its [rule packs](https://github.com/cdklabs/cdk-nag/blob/main/RULES.md) can identify configuration issues, but passing template checks do not observe existing AWS resources or simulate asynchronous helper logging during rollback. Keep that static gate and the focused helper-role/lifecycle regressions alongside the live residual check. Adding another broad rule pack or suppression does not establish cleanup success.

For escalation, supply the tested/deployed revision, selected account/region, redacted error and exact failed scenario. [Security reporting](../SECURITY.md), [current work](IMPLEMENTATION_PLAN.md) and [architecture decisions](adr/README.md) retain their own authority.


## Upstream coverage

Reviewed the complete 708-line README at upstream commit `7b9e0f1b7d45ac4c704e6f40090d029323e43c79`, SHA-256 `7f91193475878b8dae6b8566396d001e30f68c94362a8d33f4ac14fab9309cac`. This runbook was checked against maintained configuration examples, deployment helpers, CDK outputs/removal policies and tool/configuration owners; no live command was run.

| Original material | Current home or correction |
| --- | --- |
| Features, architecture, limitations | [Brief](BRIEF.md), [design](DESIGN.md) and ledger; no second architecture copied here |
| Prerequisites and local tests | [Development](DEVELOPMENT.md) and [quality](QUALITY.md); root lock replaces component requirements, no install-`latest` advice |
| Quick start and detailed infrastructure/agent deployment | Preparation, deployment, outputs and registration above; current root paths and separate agent project retained |
| Configuration and generated files | Current-input table and agent guide; generated artefacts are not maintained source |
| Agent development, tools and customisation | Ownership map, agent guide, real tool factory and coding standards; generic obsolete snippets omitted |
| Job/chat/S3 tests | Operational acceptance matrix; schedules and human continuation explicit; expected outcomes require observation |
| Six troubleshooting cases, updates and logs | Troubleshooting/maintenance above; actual names and lazy model startup replace stale assumptions |
| Cleanup, support and resources | Separate authorised resource inventory, destructive-policy warning and redacted escalation; stack destruction is not proof of total cleanup |
| Licence | [UPSTREAM.md](../UPSTREAM.md) and retained MIT-0 notice remain canonical |

### Executable deployment smoke

Run AWS_PROFILE=ambient-sandbox .venv/bin/python scripts/check_deployment.py --revision <source-sha> after installing the locked platform extra. Default authenticated mode requires --token-file, which points to a private temporary file containing a Cognito session token; never commit it or upload it as an artifact. Remove it after use. The script reads identity and the fixed amb-sandbox-MultiAgent stack, checks HTTPS frontend/assets and anonymous/authenticated agents/jobs/chats GETs, and writes dist/verification/deployment.json. Redirects are rejected, requests have deadlines and response limits, and no application write or model invocation is made.

GitHub AWS sandbox offers a manual smoke input and requires dedicated AWS_SMOKE_ROLE_ARN=arn:aws:iam::619827396949:role/ambient-github-smoke. Configure its OIDC trust for the separate ambient-sandbox-smoke environment, including required protected settings and environment variables. The existing identity-only option remains in ambient-sandbox; its role trust must not include the smoke environment. Both modes use temporary OIDC credentials. See GITLAB.md for equivalent target commissioning and least-privilege read policy. For GitHub choose operation identity and enable smoke. Both CI adapters explicitly select --mode basic: frontend/assets and anonymous rejection must pass, authenticated checks are reported as skipped, and authenticated_complete remains false. Local authenticated mode requires a token file and all checks to pass; missing or invalid tokens fail. Basic success does not establish authenticated readiness. Source revision records the runner checkout, not proof of deployed asset provenance. This harness does not check runtime frontend configuration, asset revision matching, Lambda metrics, queue backlog, alarm delivery, restoration or teardown; retain those manual runbook gates.

### Manual delivery workflows

AWS sandbox now has operation choices identity, prepare, deploy and destroy. The existing smoke option applies only to identity mode. Preparation uses no AWS identity: set repository SANDBOX_TEST_EMAIL, select prepare on main, and inspect the sandbox-assembly artifact and printed SHA256. CDK CLI is pinned to2.1146.1. The generated disposable configuration enables all application/helper role model/runtime denies and monitoring; it creates one Cognito user. Assembly contents include email/configuration metadata and application source, so keep artifacts private and their seven-day retention intentional.

Before enabling deploy, complete the bootstrap/execution policy review above, including application IAM escalation/PassRole constraints. Restrict whole-stack DeleteStack on the actual assumed CDK deployment role; an initial-caller deny does not survive role assumption. Deploy may generally have destructive update authority through CDK, so role naming alone does not establish separation. Set SANDBOX_IAM_REVIEWED=true only after this review in each protected delivery environment; the flag records operator commissioning, it does not analyse AWS policies. No bootstrap command or AdministratorAccess policy is supplied by the workflow.

Changes to helper policies or log lifecycle require protected source review/merge and a new preparation run. The digest `0e28344fa38a7f5aeab5bd596b3b425aa70f3444a66164b373380a0d6f897228` belongs to source150f60c/preparation40246861624 and cannot approve a changed source candidate. After reviewing the exact artifact, set SANDBOX_APPROVED_ASSEMBLY_SHA256 in ambient-sandbox. Select deploy on the same main commit and provide assembly_run_id from preparation. Hashes cover all packaged files and asset references must remain inside the assembly. The script verifies fixed account/region, stack set, source revision and inline no-model denies. It refuses existing application stacks, prepares each CDK change set without execution, then executes only while its immutable stack ID remains REVIEW_IN_PROGRESS (new and unexecuted). Base is created before platform. This is a first-creation rehearsal, not an update/migration workflow. Earlier live attempts exposed specific permission failures; the corrected candidate still needs fresh live acceptance.

For teardown select destroy with exact confirmation DELETE amb-sandbox 619827396949 in ambient-sandbox-destroy, using AWS_DESTROY_ROLE_ARN. Present stacks must carry the reviewed standard bootstrap CloudFormation execution role. Missing stacks are explicitly already absent; remaining stacks are deleted platform before base, using immutable IDs. A failed platform deletion stops before base deletion. No forced deletion, bucket-emptying workaround or CDKToolkit deletion is attempted. Rerun after diagnosing partial failure; deletion protection/retention may require resource-specific operator recovery.

Provider-local concurrency serialises delivery, but GitHub and GitLab locks do not coordinate. Enable one delivery provider at a time during migration. Observation is bounded to50 minutes per operation against one-hour credentials; deadline, cancellation or credential expiry means inspect AWS state before retrying, not success. The local reporting candidate writes sanitized phase/checkpoints, UTC times, source/assembly identity, stack/change-set IDs and last observed state to dist/verification/sandbox-operation.json. It checkpoints before effects and uses at most two existing CloudFormation describe reads for failure diagnostics, preferring captured immutable IDs. Verification writes sandbox-verify.json separately; both adapters initialize incomplete operation evidence before setup and always attempt finalization/upload. Missing evidence remains incomplete; runner loss can prevent upload. Protected review and provider execution remain required before another rehearsal. A successful verify receipt cannot substitute for a deployment result when provider sign-in fails. Preserve original failures when diagnostic reads fail, and leave unknown outcomes visibly incomplete; inspect CloudFormation before retrying. No automatic rollback cleanup, live smoke invocation, residual inventory or delayed billing review is claimed. Keep the existing manual acceptance gates.

Target configuration is injected: AWS_ACCOUNT_ID supplies the expected12-digit account; AWS_ROLE_ARN, AWS_SMOKE_ROLE_ARN and AWS_DESTROY_ROLE_ARN select the isolated caller identities. CDK_DEPLOY_ROLE_ARN and CDK_EXECUTION_ROLE_ARN name the reviewed delegated roles. Put these in the appropriate protected environment/provider variables; preparation needs AWS_ACCOUNT_ID and SANDBOX_TEST_EMAIL at repository/project scope. Workflow source and shared checks contain no literal target account or caller role names. Keep account/role values out of committed config; do not replace them with CI secrets pretending they are authentication credentials. Existing policy examples above describe prior commissioning, not workflow constants.

### Read-only bootstrap inventory before permission approval

Preparation does not create CDKToolkit. From the human SSO profile, first run:

```bash
aws cloudformation describe-stacks --stack-name CDKToolkit --region us-east-1 --profile ambient-sandbox
```

If the stack does not exist, leave IAM approval unset; bootstrap ownership/execution policy must be commissioned before deployment. If it exists, inspect its original template and version parameter, then the deploy/file-publishing/CloudFormation execution roles' trust, boundaries and attached/inline policies. list-role-policies and list-attached-role-policies show policy names; get-role-policy and get-policy-version provide their actual documents. get-role alone does not establish effective permissions. Keep the scope fixed to the intended sandbox, and do not attach the proposed caller policy until the delegated roles are reviewed.

Both CDK_DEPLOY_ROLE_ARN and CDK_EXECUTION_ROLE_ARN are now required during deployment verification and must equal the prepared manifest's roles. The old assembly from preparation run40188455137 remains historical evidence; source/dependency/template changes require a fresh prepare run and new approval digest after merge. Do not approve its previous digest for the corrected source.

The default CloudFront certificate does not enforce the removed TLS1.2 setting. A strict viewer TLS requirement needs a custom domain and ACM certificate; no such resource was commissioned by this maintenance. WAF and geographic restrictions remain explicit sandbox choices, and bundle-size optimisation remains separate from dependency remediation.

### Bootstrap and boundary commissioning

Current checkpoint (26 October2026): PR24 merged433123a fixes helper log-group recreation through embedded helper-role denies while preserving writes and explicit groups. Approved cleanup removed the last base/platform reservation and exact orphan; fresh namespace/resource checks are clean. Preparation40254207494 passed root/independent artifact checks and the unmodified validator, with actual assembly digestbcc948173998cb1b8718e2161c360548383dd3bd9011936dac53393d996c0cf2. Its bootstrap template matches live CDKToolkit (boundaryv3,execution-policy3v4); no additional bootstrap update is needed. The new digest awaits deployment approval; smoke remains unchecked. Preserve the toolkit/assets/welcome group and use the ledger for exact identities and evidence.

CDKToolkit exists and must be preserved. PR #21's reviewed boundary-only update was applied on25 October2026: CDKToolkit reached UPDATE_COMPLETE at23:18:06 UTC and the live default boundaryv2 matches the reviewed packet; the [consolidated checkpoint](IMPLEMENTATION_PLAN.md#consolidated-commissioning-checkpoint-25-october-2026) owns the supplied live observations and exact retained-role inventory. The separately authorised two-role cleanup completed on25 October2026 at23:10:48 UTC, with both roles absent and the namespace empty at23:11:00 UTC; the ledger owns this receipt. The unmodified packet validator subsequently passed and the separately authorised boundary-only change set executed successfully; see the ledger. Application deployment and other cloud mutations remain paused. Refresh the evidence and present a concrete plan before each separately approved change:

1. Refresh both exact retained roles, their attached/inline policies and boundaries, stack/resource ownership, and API Gateway account logging-role references across every enabled region; recheck the welcome group. Obtain separate approval to delete only those two roles after dependencies are understood.
2. Confirm the dedicated namespace is empty and run the unmodified packet validator. Do not bypass its refusal or change the namespace to evade cleanup.
3. Review an UPDATE change set for the existing CDKToolkit, preserving parameters and assets. It must contain only the expected `SandboxApplicationBoundary` modification. Execute only after explicit approval; no generic bootstrap replacement or deletion is authorised.
4. After the reporting repair merges through protected review, prepare a new source-bound assembly and digest. The previous digest cannot approve changed source.
5. Separately approve base-then-platform deployment and observe Cognito/TOTP plus harmless read-only API acceptance. Separately approve platform-then-base teardown, then residual and delayed cost checks. Preserve model/runtime denies, tracing-off rehearsal configuration and the existing budget/test limits.

The following packet preparation/validation procedure supports those gates; it grants no cloud mutation authority. No workflow runs bootstrap.

1. Set APPLICATION_PERMISSIONS_BOUNDARY_ARN in the ambient-sandbox environment to the exact same-account policy ARN you intend the reviewed bootstrap template to create. The policy need not exist for offline preparation. Keep its name/path stable; it determines an isolated application role namespace. Preserve AWS_ACCOUNT_ID, AWS_REGION, AWS_ROLE_ARN and SANDBOX_TEST_EMAIL. GitLab uses the same variable names. No target IDs or role names are embedded in workflow source.
2. After the implementation is merged and its required checks pass, run AWS sandbox operation prepare on main. Preparation has no AWS credentials/OIDC token. It builds both the sealed application assembly and sandbox-bootstrap-review artifact. It obtains only the public AWS regional provider schemas and pinned CDK bootstrap --show-template output.
3. Download sandbox-bootstrap-review into a fresh local directory. It contains a readable review template, compact bootstrap-template.json, application-boundary.json, three size-bounded execution-policy documents, deployment-caller-policy.json, hashes/source inventory and validate-bootstrap.ps1. The exact public CLI template/schema inputs are retained under inputs/ for reproduction. The exact number of execution policies can vary with configured ARN lengths; each remains within IAM's managed-policy limit.
4. From that directory run the existing validator with PowerShell on Linux under the human SSO profile. This performs reads and validations only; it never creates a stack, attaches policy or sets approval variables:

```bash
aws sso login --profile ambient-sandbox
pwsh -NoProfile -File ./validate-bootstrap.ps1 -Profile ambient-sandbox
```

The script checks the expected account, packet hashes and the dedicated application IAM path. It refuses any existing role in that path before first commissioning. It validates every exported IAM policy with Access Analyzer and the actual compact CloudFormation template; incomplete results and errors fail. Security warnings need explicit review/correction. The local aws-validation-result.json records findings and capabilities, with approved=false. No successful syntax check proves live provider permissions or constitutes authorisation to bootstrap.

The application path is /ambient-sandbox/<boundary-ARN-hash>/, and every app/helper/Cognito/API role is declared with that path and exact boundary at creation. IAM mutation is limited to that path plus the application name prefix; authority-changing calls also require the matching existing boundary. PassRole supports destination-service/path restrictions, not a boundary condition: the mandatory empty-path commissioning check excludes pre-existing unbounded roles. Trusted human administrators remain outside this delegated-role threat model.

The boundary denies IAM, STS chaining and Bedrock/AgentCore authority while allowing scoped data, logs and CDK helper work. The CloudFormation execution policies permit finite provisioning actions, require the boundary on role creation/replacement, deny its removal/modification, constrain managed-policy attachment and PassRole, and exclude human/bootstrap/OIDC identities. Generated-ID creation, certain discovery APIs and Cognito SetIdentityPoolRoles require explicitly documented broader resource exceptions; the packet lists them. This design targets a dedicated personal sandbox, not an unreviewed shared production account.

The template creates these policies, uses AWS-managed S3 encryption by default rather than a new customer KMS key, and removes administrator fallback/cross-account pipeline grants. Direct DeleteStack is denied on the delegated deploy role; update change sets can still remove resources. Standard empty ECR and bootstrap asset resources retain their normal ownership/cost/cleanup review. Do not delete CDKToolkit while application stacks depend on it.

For this existing bootstrap, use the separately approved UPDATE sequence above. Verify the resulting actual roles/policies against the reviewed packet before recording IAM commissioning in SANDBOX_IAM_REVIEWED. Keep assembly approval tied to the newly accepted source-bound assembly. Direct policy/template diagnostics are not a full validator pass, approval, or proof of effective live permissions. Additional diagnostic read permissions for failure reporting need their own review; do not broaden provisioning authority for reporting.

For an offline local packet, use python -m infrastructure.bootstrap_review with --assembly, --standard-template, --schemas, --account, --caller-arn and --boundary-arn. Start with a fresh output directory; the input check permits only BOM/CRLF transport normalisation against the pinned CLI fingerprint. The full AWS provider handler inventory remains review evidence across optional properties, not a blanket Resource:* policy.

API access and execution logs both expire after7 days, application/helper logs after14 days. Both the CDK API Gateway logging role and API account resource retain on deletion. Include the bounded role, the account setting and the separately service-created welcome group in residual inventory; application-stack deletion does not certify their removal. The first rehearsal explicitly sets enable_api_tracing=false to avoid implicit X-Ray service-linked-role commissioning; normal application configuration retains its previous tracing default. Strict CloudFront viewer TLS still requires a custom domain/certificate. WAF/geographic choices, long-term recovery and bundle performance remain separately tracked.

Primary references: [AWS provider schemas](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/resource-type-schemas.html), [bootstrap customisation](https://docs.aws.amazon.com/cdk/v2/guide/bootstrapping-customizing.html), [permissions boundaries](https://docs.aws.amazon.com/cdk/v2/guide/customize-permissions-boundaries.html) and [machine-readable service authorisation](https://docs.aws.amazon.com/service-authorization/latest/reference/service-reference.html).


## Repository-managed operational features

This is a prepared activation path, not evidence that live features are enabled. Preserve the running base/platform stacks and existing toolkit. The infrastructure-only GitHub/GitLab delivery workflow deliberately rejects this mode; do not weaken it or use its first-creation command to update the running application.

Use the shared `python -m scripts.operational_release` owner locally for repeatable releases. The repository is private and its current GitHub plan rejected the required environment protections, so operational GitHub/GitLab deployment jobs are disabled. Quality checks still run in CI. AWS CLI is restricted to read-only debugging; provisioning belongs to the repository owners and pinned CDK.

Copy `config/operational-release.example.json` into a private ignored file and set the exact approved account, model/guardrail, existing application configuration and delegated roles. Configuration must contain no credentials or application session tokens. The packet records its configuration and source, so changes require a fresh preparation and approval.

Each release has two stages, runtime then application, with the same four commands. Use a clean checkout of the exact approved commit and install with `uv sync --locked --extra platform --extra infrastructure --extra agent`; run the commands with `.venv/bin/python` or activate that environment first. Set AWS_ACCOUNT_ID and us-east-1 explicitly. Select an authorised IAM Identity Center profile with `--profile` or AWS_PROFILE; the default is ambient. The CLI verifies the exact source role ARN/RoleId, then uses SDK STS to assume the corresponding bounded action role. All operational clients use that scoped session. It never falls back to administrator credentials for routine actions.

```bash
python -m scripts.operational_release prepare --stage runtime --revision "$SOURCE_SHA" --config "$PRIVATE_CONFIG"
# Review packet.json and approve its printed SHA256 for the next step.
python -m scripts.operational_release plan --stage runtime --revision "$SOURCE_SHA"
# Review plan.json, exact templates and changes; approve the printed plan SHA256.
python -m scripts.operational_release apply --stage runtime --revision "$SOURCE_SHA"
python -m scripts.operational_release verify --stage runtime --revision "$SOURCE_SHA"
```

Set OPERATIONAL_APPROVED_PACKET_SHA256 for plan/apply/verify and OPERATIONAL_APPROVED_PLAN_SHA256 for apply/verify only after reviewing and approving the corresponding artifact. Neither command infers approval from a successful preceding job. `prepare` performs read-only AWS discovery plus credential-isolated builds. **Plan is a mutation:** it uploads approved assets and creates unexecuted change sets. `apply` executes only the exact approved change sets after re-reading their full contents and current identities. It never rebuilds or reseals the artifact. `verify` reads the deployed result; it makes no model calls by default.

After the runtime is READY, prepare a fresh directory with `--stage application` and repeat plan/apply/verify against that directory. Application preparation discovers the real runtime and current caller roles, preserves the base stack, and exports a separate administrator-only boundary proposal when necessary. Routine planning stops before publication until that proposal has been applied by an administrator and a fresh packet confirms the boundary matches. Never substitute a guessed runtime ARN or reuse a runtime-stage approval for the application stage. Use a new packet directory for each source candidate; keep prior packet/plan/evidence for reconciliation.

Retain dist/operational-release and dist/verification/operational-*.json. On interruption, rerun the same action with the same packet and approvals; the engine reconciles live immutable identities before continuing. It does not assume a timed-out mutation failed. A checkout-local process lock prevents concurrent CLI attempts from overwriting its receipt/journal; enable only one operator against this environment at a time, because locks in separate checkouts do not form a distributed lock. If AWS state cannot be proven, stop with an incomplete receipt and use read-only diagnostics. Do not delete change sets, roles or stacks to make a retry pass. Keep the packet,plan and transaction journal together for a local retry; loss of an artifact or unknown cloud outcome requires read-only reconciliation.

Verification receipts distinguish infrastructure checks from authenticated and paid acceptance. A successful read-only verification job is not proof that the whole application works. Default verify is read-only. The bounded verify role does not grant AgentCore invocation, so `--invoke-smoke` cannot currently establish paid runtime acceptance through that role. Such acceptance needs separately reviewed scoped authority; never fall back to administrator credentials. A private Cognito token file stays outside artifacts and console output. The existing acceptance matrix below defines the remaining feature evidence.

Before first execution, prepare the local SSO commissioning packet. The earlier GitHub-only packet is retired: its environment protections were rejected for this private repository. The legacy GitHub roles are unchanged and their protection enforcement has not been established. Any change to those roles requires its own explicit approval.

### One-time local SSO commissioning

`config/operational-commissioning.json` records this sandbox's exact IAM Identity Center source role ARN and immutable RoleId,plus public resource scopes. Credentials remain outside the repository. `python -m scripts.release_commissioning prepare --revision "$SOURCE_SHA" --settings config/operational-commissioning.json --operational-config "$PRIVATE_CONFIG" --output <fresh-review-directory>` builds the offline approval packet. It synthesizes eleven administrator-owned IAM resources: four action roles and their four ceilings, the fixed runtime role and its stable ceiling, and the retained runtime identity service-linked role. It creates no GitHub environments or OIDC trust. The runtime role,ceiling and service-linked role retain on stack deletion. `verify --revision "$SOURCE_SHA" --output <review-directory> --approved-sha256 "$COMMISSIONING_SHA256"` checks exact source and file inventory without applying anything.

The four action roles trust only the exact Identity Center permission-set IAM role. Before every role assumption,the CLI checks the source account,assumed-role identity and live IAM RoleId; if the permission-set role is recreated,commissioning must be reviewed again. Anyone assigned that Identity Center permission set can use this trust; it identifies a permission set,not a single person. Scoped sessions last at most one hour and are held in memory; the source profile retains its normal SSO cache. The local workstation and checked-out source must be trusted: the role boundary does not sandbox malicious code that can access the administrator's local session.

After explicit approval,prepare and inspect the separate eleven-resource IAM stack change set,then execute only the reviewed additions. Read back all role policies,boundaries and trust before routine use. Inspect current state again before changes and preserve legacy roles,provider,application stacks,toolkit and assets. AWS CLI remains read-only debugging; repository code/CDK owns provisioning. Keep the setup packet and operation reports; no approval digest is inferred from a successful build.

If a later source change alters one of those administrator-owned ceilings, do not
rerun first commissioning or let a routine role rewrite itself. Export a
`commissioning-update` review from the exact approved historical commissioning
packet/plan and a fresh current-source commissioning packet. The administrator
owner accepts only an in-place `ApplyBoundary.PolicyDocument` modification,
preserves all parameters and physical identities, and binds the complete live IAM
snapshot into the separately approved plan. It repeats that snapshot check before
execution and verifies all eleven identities afterwards. Any role, trust,
attachment, runtime ceiling, service-linked role or unrelated policy change stops.

Plan's application assets/change sets are now prepared directly with the SDK from the sealed CDK assembly. It cannot assume the legacy CDK deploy role or execute change sets; legacy trust and execution policies remain untouched. Conditional object writes preserve current asset versions. Routine roles explicitly deny IAM administration and role chaining. Apply cannot create or rewrite runtime IAM,change an application boundary,or mutate the toolkit/admin stacks. The passed legacy application executor must match the source-defined policy/trust contract,including explicit boundary immutability,no removal and no IAM outside bounded application roles. Runtime creation and mapping enumeration still require wildcard resources; application deployment retains bounded service/resource-policy administration. This is an IAM ceiling guarantee,not universal isolation from application data or invocation authority.

The observed bootstrap bucket uses the AWS-managed S3 KMS key. Preparation binds its exact ARN and bucket-key mode; runtime permissions add only version-scoped artifact read and exact-key decrypt via S3/account/encryption-context conditions. Publishing/checksum roles receive the separately reviewed key operations needed by their SDK reads/writes. Encryption drift or unsupported customer-managed keys stop the release. No key policy is changed by commissioning or by release planning.

The reviewed profile enables the existing Chat,Jobs,human handover,S3 listing/reading,signals andschedules. It binds one exact same-account/us-east-1 AgentCore runtime to the two exact current ChatExecution andTaskExecution role ARNs. Platform direct model/IAM/STS access stays denied; other platform roles retain their AgentCore deny. The worker uses unreserved account capacity and SQS maximum concurrency2,avoiding the failed20-unit reservation while the regional quota is10. No account quota increase or blanket AWS grant is needed.

### Prepare the runtime without cloud changes

Use a clean committed source,locked uv and the root dependencies. The maintained default profile uses available regional Nova Lite with a published guardrail and all four shipped tools. The runtime package uses Python3.13/ARM64 and the root lock; output/token/iteration/lifetime bounds are documented in agent/README.md.

```bash
uv sync --locked --extra dev --extra agent --extra infrastructure
uv run --no-sync python -m agent.build_runtime \
  --output dist/agent-runtime-review \
  --model-id amazon.nova-lite-v1:0 \
  --guardrail-arn "$GUARDRAIL_ARN" --guardrail-version "$GUARDRAIL_VERSION"
```

Review the ZIP/source/lock hashes and actual runtime policy before uploading. After explicit live approval,upload the exact ZIP to a content-addressed object in the reviewed versioned bucket,verify expected bucket owner/checksum and retain the returned object version. Create a private RuntimeSettings JSON using the exact fields in agent/README.md; code_version must be that actual immutable version,not a placeholder. Then synthesize with `python -m infrastructure.agent_runtime_stack --settings <private-settings.json> --output <fresh-directory>`. This command performs no upload/deploy/invocation and gates the runtime stack with cdk-nag; only documented resource-specific wildcard exceptions are accepted.

The routine runtime change set contains only AWS::BedrockAgentCore::Runtime and references the already commissioned fixed execution role. It must contain no IAM resources. Preparation requires the administrator-owned role,stable ceiling and service-linked identity role to exist and match the committed source; no role is auto-created by CI. Code versions are pinned in the deployment artifact,while the frozen role can read only versioned ZIPs under the reviewed operational-runtime/ prefix. Nova Lite,guardrail1,S3/tool scope,KMS context and model/runtime denies remain administrator-controlled. A change to those scopes requires a fresh admin proposal,not an ordinary code release.

CloudFormation does not expose AgentCore's required MMDSv2 metadata setting on the Runtime resource. The runtime plan therefore records a second exact mutation: after the reviewed stack reaches CREATE/UPDATE_COMPLETE,the bounded apply owner calls UpdateAgentRuntime with the same reviewed artifact,role,environment,lifecycle,network,protocol and explicit platform V1 plus `metadataConfiguration.requireMMDSV2=true`. It persists the runtime ID,deterministic client token and configuration digest before the request; an unknown acknowledgement is never replayed. Verification requires V1,MMDSv2,the updated version and DEFAULT endpoint to be READY. This API-only property is not permission to change other runtime settings and is not a model invocation or smoke test.

AgentCore still creates its DEFAULT endpoint and workload identity as service effects; the identity service-linked role is commissioned and retained by the admin stack first. No VPC,Gateway orInstances role is expected for this PUBLIC/serverless profile. Wait for runtime,MMDSv2 hardening and DEFAULT READY and verify exact service configuration. The separate operator log-retention readback remains required after the service-created runtime log group exists. No model agreement is accepted implicitly.

If the first runtime CREATE reaches `ROLLBACK_COMPLETE`, do not adopt it or reuse
its packet/plan. Refresh the exact stack resource, AgentCore runtime, workload
identity and log-group inventories. After separate deletion approval, run
`python -m scripts.release_commissioning cleanup-runtime` with the current clean
source, failed packet directory and its exact approved packet/plan digests. The
administrator owner accepts only one `Runtime` resource already at
`DELETE_COMPLETE` without a physical ID, proves the service residuals absent,
persists delete intent and removes only that failed stack ID. It verifies and
preserves the reviewed versioned ZIP before and after cleanup. Unknown delete
acknowledgements are never replayed; prepare a fresh source-bound packet after the
stack name is released.

### Prepare and review the existing application UPDATE

Capture fresh immutable stack IDs,current parameters,caller role ARNs from the actual Chat/job Lambda Role fields,and preserved base configuration. Do not change Cognito users,storage retention or base identities. Inspect existing enabled schedules/signals and queued messages before activation; old work may otherwise run immediately. A metadata-only readiness check found no stored agents/jobs/signals or queued work at00:25 UTC on27 October,but this must be refreshed at execution.

Use an ignored private infrastructure/config.yml matching the current base and monitoring inputs,with these deliberate operational additions:

```yaml
enable_agent_features: true
disable_agent_execution: false
enable_api_tracing: false
agent_runtime_arn: <exact-created-runtime-ARN>
agent_caller_role_arns:
  chat_execution: <exact-existing-chat-execution-role-ARN>
  job_execution: <exact-existing-task-execution-role-ARN>
```

Build the frontend and synthesize from the exact source with the existing credential-isolated offline_run owner and pinned CDK2.1146.1 (`synth --no-lookups --output <fresh-assembly>`),setting CDK_DEFAULT_ACCOUNT/CDK_DEFAULT_REGION explicitly. Do not overwrite another operator's config or reuse a dirty/unreviewed assembly. Review/seal the result with:

```bash
uv run --no-sync python -m scripts.review_agent_features \
  --assembly "$ASSEMBLY" --revision "$SOURCE_SHA" --account "$AWS_ACCOUNT_ID" \
  --boundary-arn "$APPLICATION_PERMISSIONS_BOUNDARY_ARN" \
  --runtime-arn "$RUNTIME_ARN" --chat-role-arn "$CHAT_ROLE_ARN" --job-role-arn "$JOB_ROLE_ARN" \
  --deploy-role-arn "$CDK_DEPLOY_ROLE_ARN" --execution-role-arn "$CDK_EXECUTION_ROLE_ARN"
```

The seal is not approval. After exact-digest approval,rerun the same command with `--approved-sha256 "$APPROVED_OPERATIONAL_SHA256"` before any asset publishing or change-set creation. Verification checks controls and file hashes without rewriting the seal. The bootstrap review generator accepts the same operational identities through --agent-runtime-arn,--chat-execution-role-arn and--job-execution-role-arn; they must match the sealed descriptor. Generate its packet using the retained pinned standard template/provider schemas and existing caller/boundary arguments.

If inputs/admin-review.json says admin_required=true, export the administrator-only proposal with `python -m scripts.release_commissioning boundary --revision "$SOURCE_SHA" --release-directory "$APPLICATION_PACKET" --packet-sha256 "$PACKET_SHA256" --output <fresh-admin-review-directory>`. This command only exports the sealed existing/desired templates,stack identity,parameters and runtime/caller bindings. It performs no AWS mutation and grants no routine execution authority.

Under a separate administrator approval,review a CDKToolkit UPDATE preserving all parameters/assets. Only SandboxApplicationBoundary.PolicyDocument may change in place; preserve every execution policy,trust and other resource. Use SSO/admin credentials through the reviewed repository/CDK path,never a routine release role or AWS CLI provisioning. The initial namespace-empty validator remains unmodified and cannot certify this existing-role update. After admin execution,verify the live default policy and create a NEW application preparation packet. Routine plan/apply rejects every non-no-op toolkit change before publishing assets.

Next review the platform-only application UPDATE from the sealed operational assembly,using the existing bounded application execution role. Base must have no substantive change; preserve all data identities. Expected platform changes are the two caller permission sets,worker concurrency removal,SQS maximum2/enablement,scheduler enablement and reviewed code/frontend assets. Reject unexplained changes,deletions or replacements. Do not hotswap,disable rollback or run destroy/recreate to enable features. Wait for UPDATE_COMPLETE and read back actual role policies,worker/mapping/rule controls and runtime endpoint.

### Observe end-to-end results

After approved activation,register the returned runtime ARN in Agents; capability labels are descriptive and do not install tools. Sign in normally with TOTP and use the selected agent:

| Test | Input / action | Required evidence |
| --- | --- | --- |
| Greeting | Chat: reply exactly Hello world,without tools | Chosen runtime responds; reply survives refresh |
| Text tool | Ask inspect_text to inspect exactly Hello world | Actual runtime execution_trace names inspect_text and its result has11characters/11UTF-8bytes/2words/1line; an LLM claim alone is insufficient |
| Job | Create/execute one user-initiated hello-world job | Queue/worker/runtime/result status and stored conversation complete for the same IDs |
| Human handover | Ask ask_human for a greeting preference,then answer | Question is surfaced; continuation resumes and result persists |
| S3 tools/signal | Use only a tiny hello.txt in an approved test prefix; list then read; optionally enable a matching signal | Actual scoped tool calls and one intended job; no broad file access or repeated dispatch |
| Schedule | Create one deliberate one-time hello-world schedule | One admitted execution and recorded completion; no lingering recurring test job |

Runtime responses expose execution_trace; Chat currently stores the answer/question,not the full tool trace. Inspect a controlled direct-runtime response privately to prove tool use and distinguish that evidence from the UI path. Do not export tokens or arbitrary response bodies to CI logs. The operator should set/read back14-day retention on the exact service-created runtime log group after it exists; do not create a competing group.

Use a small initial allowance (for example US$1 within the existing monthly budget) for a handful of short tests,not an enforced billing cap. Model,guardrail,AgentCore CPU/memory,logs and S3 charges are separate. Output512/iterations3/session300seconds bound execution but do not cap aggregate spend or future scheduled jobs. Review actual usage after testing and preserve explicit cleanup/retention decisions. [AgentCore pricing](https://aws.amazon.com/bedrock/agentcore/pricing/) and [runtime cost guidance](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/harness-operations.html) own current rates; no paid capacity commitment is added.

Commissioning diagnostic disposition: Access Analyzer may warn about literal `StringEquals` on s3:if-none-match='*'; keep the literal comparison required by [S3 conditional writes](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes-enforce.html). Trust diagnostics may recommend a branch-specific subject and audience confirmation. The actual GitHub subject is the exact immutable environment subject; branch enforcement therefore lives in the proposed GitHub environment restrictions and must be read back before role use. The sts.amazonaws.com audience matches the registered provider and existing working trust. Do not remove immutable IDs,add wildcard subjects or weaken conditional writes merely to clear diagnostics. Validation findings and protected settings are separate from IAM execution acceptance.
