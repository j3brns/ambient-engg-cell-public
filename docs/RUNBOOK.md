# Ambient application runbook

This runbook owns operational guidance for the maintained Ambient application. Historical source attribution is recorded in UPSTREAM.md and the coverage note below.

The maintained application is `src/ambient_cell`, with root `frontend/`, `infrastructure/` and `agent/` deployment assets. These are required application components, not import remnants. [UPSTREAM.md](../UPSTREAM.md) maps ownership and preserves the licence. [The ledger](IMPLEMENTATION_PLAN.md) owns verification status. Current evidence is mocked/emulated; deployment, actual AgentCore CLI compatibility, model invocation and AWS wiring require a separately authorised live gate.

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

## Cleanup

Cleanup is a separate authorised change. Inventory the base/multi-agent stacks, separate AgentCore CLI project/runtime, execution role/policies, generated artefacts and any manually provisioned resources first. Export or retain data/evidence required by the owner before removal.

The maintained CDK source sets `RemovalPolicy.DESTROY` on several tables, buckets, queues and logs. Destruction can therefore remove application data. CDK stack deletion does not by itself establish removal of the separately provisioned AgentCore runtime/project, IAM role or all external resources. Review the selected CLI's deletion contract and stack dependencies; do not repeat the upstream claim that `cdk destroy --all` removes every AWS resource. Check for retained/failed resources, ongoing charges and lost access after the approved cleanup.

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
