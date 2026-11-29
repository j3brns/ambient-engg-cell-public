# Development

Run `node plan-review.mjs` from `contracts/browser` after installing the locked frontend and browser dependencies and Chromium. It starts an opt-in loopback Vite server for the offline plan-review harness. The existing browser suite includes this contract.

The Jobs A2UI browser contract reads the surface from the mocked Jobs detail response. Its shared fixture also drives the Floci producer contract. To replay the actual producer output, run the browser contract with `A2UI_JOB_CAPTURE` set to the absolute path of `dist/verification/a2ui-job-capture.json` from `make contract-check` or the CI artifact.

The maintained Ambient application is an installed Python package, with root frontend and infrastructure delivery surfaces. [UPSTREAM.md](../UPSTREAM.md) records original source provenance; [the ledger](IMPLEMENTATION_PLAN.md) records acceptance. Kiro and live AWS reproduction remain separate work.

## Locked setup

Use Linux or a clone on the WSL Linux filesystem. Have uv 0.11.33, Git, Bash, GNU Make, jq and ripgrep on PATH. The root pyproject.toml and uv.lock are the single Python dependency authorities. The repository pins Python 3.11.14. Extras select platform, agent, infrastructure and development dependencies. Bootstrap downloads and runner packages are not fully hermetic.

```bash
make setup
# Stage source, owning docs and regenerated knowledge together.
make check
make runtime-check
```

Run `make setup` once per fresh clone to sync the locked development environment, install the pre-commit hook, and prepare its hook environments. It is safe to rerun. Linked worktrees share the installed Git hook with their clone.

For the [task provenance pilot](../CONTRIBUTING.md#task-provenance-pilot), run `make tk-setup` on Linux or the WSL Linux filesystem with `curl` and GNU coreutils. The target checks the SHA-256 of the pinned `wedow/ticket` v0.3.2 script before installing it into this clone's `.venv`. Use `uv run --locked --extra dev tk ready` to inspect the tickets. Ordinary development setup has no `tk` download.

`make check` runs Ruff, formatting, module size, dependency boundaries, tooling tests, staged docs/knowledge, wheel/sdist installation proof and pinned UBS. `make runtime-check` uses a separate .venv-runtime environment and installs the package without editable paths, runs platform, CDK and agent checks in separate processes, records branch coverage, and cold-imports deployed entrypoints outside the checkout with SDK HTTP denied. Separate processes keep fixture-level SDK doubles from leaking across suites. The separate runtime environment prevents development-tool sync commands from replacing the installed candidate during verification. Tests use dummy credentials, disabled metadata, null AWS config files and a closed loopback endpoint. No live guardrail test or AWS deployment runs.

Node 22.14.0 is selected in CI. From frontend, run npm ci, npm run format:check, npm run lint and npm run build. Prettier is pinned in its lock and also formats the browser contract scripts. From contracts/browser, run npm ci, npx --no-install playwright install --with-deps chromium, then npm test. Browser fixtures inject synthetic authentication/configuration and fail unexpected external requests. The metadata contract verifies the actual revision and a clean source tree after building. `make frontend-check` wires those commands; `make verify` combines the local quality/runtime/frontend gates.

Both frontend CI jobs build the opt-in Jobs clarification fixture separately. From `frontend`, set `VITE_A2UI_PROTOTYPE=1` and run `npm run build -- --outDir ../dist/verification/a2ui-site`. From `contracts/browser`, set `A2UI_BROWSER_CONTRACT=1` and run `node jobs.mjs`. The test verifies fixture-driven rendering, keyboard submission and reload. It checks that incomplete messages, unsupported components and actions, and an incorrect response binding fall back without submitting. The standard Jobs test injects the valid fixture too and verifies that the normal build ignores it. The separate output directory keeps the standard frontend artifact available.

## Emulated service contracts

Start the pinned Floci service using contracts/ambient/compose.yaml and a bounded DynamoDB list_tables readiness check. Install the root package with development/platform extras and run make contract-check. The test fixture restricts real SDK HTTP to loopback or the exact internal CI alias floci, while AgentCore replies are scripted. Always stop the service after testing. Tests do not prove Lambda event delivery, IAM enforcement or AWS consistency. Native Floci execution from the verified OCI image is a local alternative where Docker is absent; CI exercises the pinned image as a service.

## Build and deployment ownership

Runtime code lives under src/ambient_cell. The pure domain imports only the standard library; platform AWS adapters and the baseline framework agent cannot import each other's implementation. CDK uses the source package root and qualified Lambda handlers, with paths resolved from infrastructure files. `python -m infrastructure.app` reads infrastructure/config.yml; copy config.example.yml only for an explicitly authorised synthesis/deployment. Offline tests supply disposable configuration and perform no account lookup.

The agent starts as python -m ambient_cell.agent with explicit AMBIENT_AGENT_CONFIG or the documented agent/config.yaml deployment input. Its source artifact builder derives primary dependencies from root [agent], ships licence notices and a real application entrypoint, and never resolves AWS credentials. Existing deployment role/policy/guardrail steps remain explicit; their live CLI contract is unverified. The Dockerfile uses the pinned Python image, pinned uv and root lock. CI builds that image from example configuration and probes its real /ping endpoint with container networking disabled, without invoking AWS; local Docker absence is reported rather than called a pass.

Vite emits version.json into dist and serves stable development metadata without modifying tracked files. SOURCE_DATE_EPOCH makes metadata reproducible; source archives without Git explicitly report unknown. Local deployment inputs, generated CLI projects and build outputs are ignored.

## CI and maintenance

The AWS credential action is pinned to v6.3.0 (e1253824e5c10ff9df46874f81ed3ec929e19cfd), whose declared runtime is Node.js 24. The earlier v5.1.0 pin declared Node.js 20 and produced a runner deprecation warning. This upgrade requires a fresh manual identity run after merge; static verification does not prove federation.

The manual AWS sandbox workflow runs only from main and uses the ambient-sandbox GitHub environment. Set environment variables AWS_ROLE_ARN and AWS_REGION; never add static AWS keys. Its only AWS operation after OIDC role assumption is sts:GetCallerIdentity, with a 15-minute session and an explicit expected-account check. A successful run proves federation to the selected role, not deployment permissions or application readiness. The initial role has no attached deployment permissions. Review the environment's main-only deployment rule separately from the workflow condition.

Keep the Actions allowlist limited to GitHub actions and the pinned aws-actions/configure-aws-credentials action, with full commit SHAs required. The documentation workflow packages the Pages tar archive directly and uses the pinned upload-artifact action: the former upload-pages-artifact composite internally referenced a version tag and was rejected by SHA enforcement. Preserve the github-pages artifact name and one-day retention expected by deploy-pages.

GitHub Quality and mocked reproduction run on pull requests; the runtime workflow also checks main and the maintained-refactor branch. Both adapters use the same Make, lock, tests and image pins. GitLab activation, runner Docker access and unverified provider differences are in [GITLAB.md](GITLAB.md). Required protected checks and human merge controls require repository configuration; source files alone do not enforce them.

CLAUDE.md imports AGENTS.md. Use the [knowledge index](../knowledge/index.md), source records and ADRs for context; raw sessions remain private. Keep lessons routed through [session review](SESSION_REVIEW.md), not appended as duplicate rules. The historical one-shot import workflow was retired after verified history import; its receipt and commits remain available.

## Documentation site

Run `make docs-site` with pinned uv to stage canonical publication sources, build the locked Zensical site and check generated output. `site/` and `publication-docs/` are generated and ignored. Preview with `uv run --locked --extra docs zensical serve` after staging. The authored landing page and assets live in `documentation/`; existing application and contributor documents remain canonical in their owning paths. The staging script selects published pages explicitly.

Both CI providers run the same build; documentation changes must preserve both adapters. GitHub Pages and GitLab Pages deployment remain conditional on `DOCS_PAGES_ENABLED=true` and verified hosting visibility. Symphonic's existing cinematic scene clips and posters provide the carousel; see asset provenance. Test pause, manual scene selection, reduced motion, failed-video fallback and desktop/mobile widths whenever changing the hero.

## Operational ownership

Use [the runbook](RUNBOOK.md) for configuration, authorised deployment, registration, troubleshooting and cleanup. This guide owns development and local verification. Blank guardrail identifiers in agent/config.example.yaml are placeholders: model invocation fails closed until both configured values are supplied, except for the explicit local-development opt-out. A passing healthcheck does not prove guardrail or model readiness.

The maintained example uses `text_inspection`/`inspect_text`. Local agent configurations using the retired `calculator` type must be updated explicitly. Dependency locking and installed source-artifact checks must show that SimpleEval is no longer a runtime dependency.


## Runtime retention and observability configuration

infrastructure/config.yml now accepts retain_data_on_delete (a boolean, default false for the disposable baseline). Set it true before a production deployment: application buckets/tables and the Cognito user pool retain data on stack deletion, DynamoDB/user-pool deletion protection is enabled, and explicitly managed access/helper logs are retained. Review existing physical resources and cdk diff before changing the setting; it does not retrofit backups for S3 or cancel TTL/lifecycle expiration. Production deletion and resource replacement remain operator-reviewed operations.

Application Lambda logs and CDK helper Lambda logs retain14 days; API access logs retain7 days. The pinned CDK CustomResourceConfig retention feature is supplemented with explicit LoggingConfig for the low-level S3AutoDeleteObjects helper that otherwise uses an indefinite default. That CDK configuration API is experimental in the pinned library; synthesized properties are tested rather than assumed. No extra SDK/dependency or logging service is introduced.

monitoring.enable_cloudwatch_alerts now controls30 CloudWatch alarms and9 log-derived metrics routed to the existing SNS topic. Confirm the subscription and test notification delivery after a separately authorised deployment. These resources incur CloudWatch charges; the previous infrastructure-only cost estimate was unmeasured and must be reviewed with this changed template. Setting the flag false omits the alarm resources, not the service logs. GitHub/GitLab still use the same underlying offline runtime/contract/synthesis commands; no live monitoring gate or deployment workflow is added.

GitHub documentation builds and private workflow artifacts remain enabled; Pages packaging/deployment additionally requires a public repository. This honours the owner's disabled Pages setting for the private repository, even if an old DOCS_PAGES_ENABLED variable remains true. No hosting visibility setting is changed by CI.

Retained-data mode applies the CloudFormation retention policy to each provisioned Cognito user as well as its pool. Pool deletion protection alone does not protect separately declared user resources during stack teardown. Disposable mode explicitly permits deletion of both; review this in the synthesized base template.

The deployment smoke script uses the locked platform extra (boto3), independently of runtime installation. That extra also installs Botocore's CRT dependency so the maintained local `aws login` profile can be loaded by the SDK rather than working only in the AWS CLI. Both provider adapters invoke scripts/check_deployment.py with --mode basic and retain its redacted JSON report. Basic acceptance requires every frontend and anonymous rejection check to pass; authenticated checks remain explicitly skipped and authenticated_complete stays false. The default authenticated mode requires --token-file and every check to pass. Dedicated smoke role variables are required; delivery permissions and credentials are never inferred from the deployment role. See RUNBOOK.md and GITLAB.md for execution and commissioning.

Sandbox delivery uses scripts/sandbox_delivery.py for offline assembly preparation, digest verification and fixed-target first deployment/teardown. Both CI providers invoke the same commands. Preparation installs the locked infrastructure/platform extras and builds frontend via npm ci; CDK CLI uses exact aws-cdk@2.1146.1. Delivery never regenerates the reviewed assembly. See RUNBOOK.md for configuration, protected approval variables and uncommissioned IAM gates. New network operations remain opt-in manual jobs, outside ordinary verification.

Target account and caller/delegated role identities now come from provider variables, with missing/wrong-account configuration rejected. Workflow literals have been removed at the user's request; templates and receipts still identify the actual target at execution.

GitHub delivery selects the raw action-specific ARN into a step output after requiring it; missing destroy configuration cannot fall back to the deploy identity.

Frontend security maintenance moves react-router-dom to7.18.4 (React18 retained), Vite to7.3.7 and the locked source-map-js to1.2.2. Stale router overrides are removed; the navigation hook imports its declared package. npm audit --audit-level=moderate now runs in both native frontend CI adapters, make frontend-check and sandbox preparation, so known moderate/high findings fail those gates. Registry availability remains a network prerequisite and a zero report covers known advisories, not all vulnerabilities.

The frontend lock uses minimatch 11 for typescript-eslint and minimatch 3 for ESLint. The brace-expansion override applies only to minimatch 3 so minimatch 11 can use its declared 5.x dependency. After refreshing the lock, use `npm ls minimatch brace-expansion --all` to verify both dependency paths.

Deployment verification now checks that injected CDK_DEPLOY_ROLE_ARN and CDK_EXECUTION_ROLE_ARN equal both stacks' sealed manifest roles, resolving the standard AWS partition token before comparison. Configure both in the deployment environment as well as the execution-role variable in destroy. No AWS policy is changed by this validation.

## Offline bootstrap and policy preparation

infrastructure/bootstrap_policies.py owns finite execution-policy and application-boundary generation. infrastructure/bootstrap_review.py combines them with the fingerprinted CDK2.1146.1 standard template and official AWS provider inventory, embedding managed-policy resources in a review candidate. Account, exact caller ARN and immutable boundary ARN are explicit configuration. No AdministratorAccess fallback, automatic policy attachment or bootstrap invocation is provided.

Both prepare adapters use the same python -m scripts.sandbox_delivery interface from the repository root. Module execution replaces direct script invocation so shared infrastructure owners import normally; no sys.path shim is used. Preparation uses a protected environment for configuration/review access but receives no OIDC token or configured AWS credential. Its subprocess owner strips AWS credential/profile/web-identity/container sources, disables instance metadata and directs SDK traffic to a closed loopback endpoint while retaining public schema downloads. GitLab action:prepare is not a deployment approval record. The separate review artifact contains a hashed PowerShell validator with only four read/validation operations, not an apply command.

Application role controls attach the exact boundary and its dedicated namespace to every role, including low-level helpers. The boundary applies whenever configured; the additional model deny applies in no-agent rehearsal mode. Missing/foreign-account boundary configuration or an out-of-namespace role fails assembly preparation/verification. Role mutation requires the existing matching boundary, and initial commissioning requires the path to be empty. Optional normal configurations retain their prior defaults when no boundary is configured.

API execution logs now have explicit7-day retention and stage dependency ordering. enable_api_tracing defaults true in normal configurations; preparation sets false for the limited first rehearsal. Invalid inherited Bedrock IAM service prefixes have been normalised to bedrock, without allowing model execution through the rehearsal boundary. See RUNBOOK.md for concrete configuration and validation steps.


The CloudFormation execution policy separately allows GetParameter/GetParameters on the exact same-account, us-east-1 /cdk-bootstrap/hnb659fds/version parameter. CloudFormation resolves the CDK SSM template parameter under its execution role; application-prefix SSM grants and caller/deploy-role reads do not grant that authority. No bootstrap writes or application-boundary SSM reads are added.


Cognito authenticated-role PassRole has a separately reviewed exception: same-account boundary-derived role path and the base-stack amb-sandbox-ambsandboxAuthenticatedRole name pattern, without PassedToService. Lambda/API Gateway retain their destination-service condition. Cognito role trust remains federated, restricted to the created identity pool audience and authenticated identities; the mandatory boundary and namespace protections still apply. This is a deliberate authorisation expansion for that role pattern, not a proven diagnosis of Cognito condition context.


The frontend owner explicitly names the pinned BucketDeployment AWS CLI layer <application-prefix>-FrontendDeploymentAwsCli through its typed CloudFormation resource. CDK otherwise strips hyphens from the helper name, escaping the execution policy layer prefix. The pinned child/type check fails synthesis if the dependency shape changes; it does not widen IAM grants. Existing template references retain the same logical resource identity.


Live boundary v2's PR21 exception allowed only welcome-group creation; deployment40245182068 proved that insufficient for the subsequent stream-discovery step. The source candidate described below replaces that creation-only ceiling with the documented bounded logging contract; it is not yet applied. aws:PrincipalArn uses the IAM role ARN including path, not the STS session ARN.


Sandbox adapters initialize the existing operation receipt through the standard-library-only scripts.sandbox_reporting command immediately after checkout, before dependency setup. They checkpoint authentication before sign-in and finalize with the adapter job status on failure or cancellation. Verification has its own sandbox-verify.json; its success cannot stand in for deployment. Preparation now retains operation evidence on failure as well as success. An interrupted runner or failed checkout can still prevent finalization/upload; a missing receipt or completed:false is incomplete evidence, never deployment acceptance. The focused adapter tests execute the configured reporting commands under failed setup/authentication and cancellation without AWS access.


The reporting owner validates saved receipt identity and the complete bounded field schema before adapter finalisation. Invalid or unknown nested fields reset to an incomplete receipt. Its shared run_reported wrapper catches receipt storage failures as well as operation failures; report-write failure returns nonzero with a fixed incomplete summary and the original safe error classification when available. A missing artifact is never acceptance.


The welcome boundary now follows the documented AmazonAPIGatewayPushToCloudWatchLogs action contract: group creation/stream discovery/filtering on the exact welcome group, stream creation/event writes/event reads only on its log-stream ARNs, with the existing dedicated API-role PrincipalArn condition on both statements. Existing DescribeLogGroups discovery is unchanged. No wildcard group, deletion, retention, export or subscription authority is added. Welcome is account-level shared logging: event reads/writes and storage are deliberate added authority; its retention is not covered by application7/14-day policies.


CloudFormation execution needs read access to the externally published Powertools layer used by the nine application Lambdas. The policy generator appends ReadPowertoolsLayerVersion, allowing only lambda:GetLayerVersion on `arn:aws:lambda:us-east-1:017000801446:layer:AWSLambdaPowertoolsPythonV3-python313-x86_64:7`. Appending preserves existing policy partitioning; the application boundary and Lambda runtime permissions are unchanged. No layer publishing, deletion, wildcard version or unrelated publisher access is added. The source still attaches the existing layer; this correction does not bundle dependencies or approve another deployment. The bootstrap review and application source remain separately bound to their reviewed candidates.


Helper log groups remain explicitly CloudFormation-owned, with the existing names,14-day retention and retained/disposable removal policies. Both actual helper execution roles (S3AutoDeleteObjects and BucketDeployment) now embed a deny of logs:CreateLogGroup for all resources; their existing stream/event writes remain unchanged. A delayed logging attempt after group deletion must not recreate an unmanaged group and block the next stack creation. The deny is part of the role at creation, not a separately deletable policy resource. Low-level provider statements use its public add_to_role_policy API so the rehearsal deny preserves existing provider statements; repeated aspect visits do not duplicate it. No LogRetention helper, name rotation, new bootstrap grant or IAM expansion is introduced. The embedded deny is intended to prevent group recreation while effective; IAM propagation and late log delivery during live rollback remain a separate acceptance gate.


Infrastructure-only rehearsal (`disable_agent_execution=true`) now sets the job-execution Lambda's reserved concurrency to0, disables its SQS event-source mapping and disables the scheduler rule. This prevents job execution and background polling/enqueueing without reserving scarce account concurrency. Normal configurations retain reserved concurrency20 and enabled triggers; read-only Agents/Jobs/Chats handlers are unchanged. Both provider adapters obtain these settings from the same preparation owner. No quota increase, IAM grant, construct-ID/name change or bootstrap update is introduced. Synthesis tests cover all normal/retained/rehearsal modes and reject non-boolean configuration; deployment on the actual account remains a separate acceptance gate.


## Explicit operational agent profile

The existing default and infrastructure-only templates remain unchanged. An existing sandbox can opt into one reviewed AgentCore runtime with `enable_agent_features: true`, `disable_agent_execution: false`, an exact `agent_runtime_arn`, and `agent_caller_role_arns` containing exactly `chat_execution` and `job_execution`. Each value is the corresponding existing IAM execution role ARN, including its boundary-derived path; obtain and verify the physical identities before preparing an UPDATE. Wildcards, missing pairs, endpoint ARNs, foreign accounts/regions and swapped caller roles are rejected. This profile is fixed to amb-sandbox/us-east-1 with the mandatory application boundary.

Operational jobs use the account's unreserved pool and SQS MaximumConcurrency2; scheduler and queue polling are enabled. This avoids a positive reservation in a low-quota account while bounding queued worker fan-out. Direct API requests and Chat still share account capacity; this is not a global token/spend/concurrency budget. Normal mode retains its existing20 reservation; infrastructure-only mode retains0 and disabled triggers. Review existing jobs/signals before activation because stored schedules may start processing.

`infrastructure.agent_access.build_platform_policies` and the bootstrap review command accept the exact runtime and two caller roles. CLI inputs are `--agent-runtime-arn`, `--chat-execution-role-arn` and `--job-execution-role-arn`; omitted inputs preserve the previous packet byte-semantically. Execution policies are unchanged. The application boundary permits only InvokeAgentRuntime on that runtime and its DEFAULT endpoint for the two exact principals, denies other AgentCore callers/resources, and preserves platform direct-Bedrock/IAM/STS denies. Identity policies independently bind the same exact caller/runtime. All other application/helper roles keep their full no-agent deny. The runtime's own model/tool execution role is separately reviewed; this does not grant platform roles direct model access.

These candidates require the separate approved UPDATE procedure. The first-creation infrastructure-only delivery validator deliberately rejects operational assemblies, and the original namespace validator remains unchanged; neither is bypassed to enable a live app. Physical-role replacement requires a newly reviewed exact caller binding. Local IAM/synthesis tests establish intended policy and template scope, not live permission or runtime acceptance.

The operational runtime uses version-specific GetObjectVersion access for its code object,regional log discovery and a managed-policy size check before synthesis. Its reviewed CloudFormation resource explicitly selects AgentCore platform V1; the post-create MMDSv2 update repeats and verifies V1 rather than depending on an omitted service default. The operator creating/updating AgentCore still needs its separately reviewed artifact-read permissions. Package source cleanliness includes every copied source owner, including ambient_cell/__init__.py and the retained licence.


`python -m infrastructure.agent_runtime_stack --settings <reviewed-json> --output <fresh-directory>` applies AwsSolutionsChecks and fails on any unsuppressed CDK warning/error. The runtime role and its own boundary have only resource-specific IAM5 exceptions: generated runtime log names/streams,read-only selected signal objects,and Resource:* for regional log discovery and namespace-constrained metrics. The accompanying action/resource/condition contracts prevent that last exception from concealing a future policy expansion. This strict gate is specific to the new runtime stack; it does not rewrite the existing application's separately reviewed warning policy. Inspect the generated nag CSV alongside the template before commissioning.

Runtime package inputs must be ordinary tracked files/directories,not symlinks to external sources; the builder verifies this before staging so the source revision binds the copied bytes.

The source guard checks ancestor directories as well as leaf paths. Runtime ZIPs normalize dependency RECORD metadata to exclude omitted host-specific launchers/bytecode, keeping the archive portable and repeatable without changing dependency code or dropping unexplained missing-file records.

Before publishing assets or creating an operational UPDATE change set, rerun review_agent_features with --approved-sha256 and all reviewed inputs. Verification never rewrites the seal; packet generation additionally binds operational boundary inputs to that sealed descriptor.

Runtime synthesis reads warning/error annotations from the emitted cloud-assembly manifest, avoiding nested JSII MetadataEntry conversion while preserving the strict gate. Runtime source-binding Git reads have explicit30-second timeouts; a hung metadata command cannot leave preparation waiting indefinitely.


Operational release uses the source-bound local SSO procedure in RUNBOOK.md.
The additive GitHub/GitLab operational deployment adapters are removed because
required reviewers were unavailable for the private repository. Neither provider
selects or obtains the new operational action roles; quality CI and legacy sandbox
jobs remain separate. Local packet/plan validation and explicit approvals remain
required before privileged actions.

The operational release CLI is stdlib-importable for adapter reporting before dependency installation. Heavy SDK/CDK/build imports stay inside execution paths. It checks exact clean source and approved packet/plan identities before cloud clients; mutable receipts are separate from sealed inputs. Use injected clients in tests,never AWS CLI provisioning or live resources.


Operational retries use the locally retained packet, plan and transaction journal.
The obsolete GitLab job-artifact transport has been removed. Preserve original
receipts and validate source/digests before any resumed action.
Operational release transactions use the shared `release_cloud` owner for both CI
adapters. Planning publishes a checksum-verified, immutable runtime object
version and creates reviewable change sets; application never executes an
unapproved set. The sealed plan includes full paginated resource changes, exact
templates, stack IDs, parameters and execution roles. Intent is retained before
provider writes. Resume accepts only matching live identities and execution
tokens; unknown outcomes require inspection instead of automatic retries.
Unchanged templates produce verified no-op entries. Empty-work checks apply when
activating disabled controls; later operational updates refresh work counts
without requiring historical jobs to be deleted.
Operational release preparation accepts only the public fields in
config/operational-release.example.json; arbitrary environment variables, credentials
and unknown nested settings are rejected before SDK clients. The packet owner reads
existing immutable stack/resource/role identities and builds in credential-isolated
subprocesses. Both stages build the frozen ARM64 runtime package; application preparation
requires an actual READY runtime/default endpoint and verifies the versioned S3 checksum
against that fresh package, then compares the runtime template and unchanged base stack.
Immutable packet inputs live under inputs/ and are hashed separately from mutable
plan/report journals. Preparation uploads nothing and grants no execution approval.

Operational change sets use direct SDK requests with only `NAMED_IAM`. The
application publisher reads sealed CDK file assets without invoking the CDK
deploy CLI or assuming its deployment role. Templates containing transforms or
nested stacks are rejected.
Apply first attributes and waits for previously started executions, then checks
live authorization before any new execution, sharing one bounded deadline.

Application planning conditionally publishes sealed file assets to the existing
versioned bootstrap bucket and binds their object versions in the reviewed plan.
Existing CDK ZIPs are reused only when every contained file matches the sealed
source; different ZIP timestamps/compression alone do not require replacement.
The full platform template uses a content-addressed, immutable S3 version in the
CreateChangeSet request. CloudFormation keeps its existing execution role and
parameters. Neither the publisher nor the planning role executes change sets.
Ambiguous upload outcomes retain intent and require inspection; apply rejects
latest-version drift because CDK application assets reference unversioned keys.
Operational preparation discovers encryption on the existing bootstrap code bucket
using `s3:GetEncryptionConfiguration` and, for its AWS-managed S3 key,
`kms:DescribeKey` on `alias/aws/s3`. These are diagnostic reads; this change does
not grant the preparer permissions. The packet records the resolved key ARN and
bucket-key mode. The runtime role and boundary receive only `kms:Decrypt` for
that key, restricted to S3, the owning account and the code object context
(or bucket context when bucket keys are enabled). No key policies or grants change.
`infrastructure.release_permissions.build_permissions` is the offline owner for the
four operational action policies. It validates the existing account, region,
bootstrap bucket, observed IAM inventory, scheduler/queue/table and encryption key;
it performs no SDK calls. Plan publishes only conditional new S3 objects and
creates named change sets, with no role assumption or execution grant. Apply
executes only the runtime and platform stacks. Administrator-owned runtime roles,
permission boundaries and the bootstrap stack remain immutable routine inputs. Existing CDK roles are read-only inputs;
only the platform's existing execution role may be passed to CloudFormation.
Read-only IAM metadata uses the derived application path and fixed CDK qualifier
patterns to fit the 6144-character managed-policy limit. AWS-managed policies are
read as metadata, never attached by these grants. Encryption discovery is separate
from key use: decrypt grants require the exact key, S3 service, account and
bootstrap object encryption context. Apply drops unnecessary data-key generation
and compresses the three source-validated execution-policy identities to a
single-character read-only ARN pattern after their exact inventory is checked.
Other profiles retain their reviewed documents so commissioning changes only the
Apply boundary.
`infrastructure.release_permissions.build_permissions` owns the four routine release
profiles without SDK effects. It validates account, region, bootstrap bucket,
observed IAM inventory, scheduler/queue/table and encryption key. Plan publishes
conditional new objects and creates change sets only for runtime/platform; apply
executes only those two stacks. CDKToolkit and the admin commissioning stack are
read-only. Routine IAM permissions are reads plus exact PassRole: plan may pass
the existing CDK executor to CloudFormation; apply may pass the fixed admin-owned
runtime role to AgentCore. All profiles explicitly deny IAM policy, trust, boundary
and role mutation and STS role assumption, except Apply's exact conditioned
`CreateServiceLinkedRole` grant for the already commissioned AgentCore runtime
identity role. Apply also carries the regional permission-only
`PassCapacityProvider` dependency required by the Runtime CloudFormation handler;
that wildcard is also region-bound and requires CloudFormation as the first service
in a forward-access session. Runtime creation additionally requires the exact
stack/logical-ID request tags, while the reviewed serverless template cannot select
a capacity provider. The Apply boundary grants no other IAM create operation, even
though its broad explicit `iam:Create*` deny is omitted so this one exact grant can
be effective. IAM reads include the admin CI/runtime roles, their ceilings and the
existing runtime identity service-linked role.

AgentCore checks `CreateAgentRuntimeEndpoint` and `TagResource` against
`runtime/*` before the runtime has a name-derived ARN. The apply boundary includes those actions in the
same Region, CloudFormation-first, stack-tag and logical-ID constrained creation
statement. Its wildcard resource is broader than the named runtime; the exact
condition and counterexample tests are part of the commissioning review.

Runtime readback validates the CloudFormation runtime ID and accepts `Ref` as
either that ID or its exact regional ARN; it checks the resulting ARN against
the AgentCore response before verification or hardening.
The DEFAULT endpoint must be READY and its live version must match the runtime;
AWS may omit `targetVersion`, but a supplied target must also match.

Agent registration trims only leading and trailing whitespace from a typed runtime
ARN before enforcing the exact AgentCore ARN shape. Embedded or malformed values
remain rejected.

`executor_policy_documents` returns the source-owned existing CDK execution policy
documents for live comparison before delegation. Their BoundaryImmutable,
NoBoundaryRemoval and NoIamOutsideApplicationRoles denies prevent the passed
executor from editing admin-owned roles or managed ceilings. This establishes
immutable IAM administration boundaries, not a claim that all effective service
permissions are immune to resource-policy changes. Live policy/trust verification
and protected source approval remain required. Model/tool/data-scope changes need
an admin-owned proposal; routine releases cannot rewrite those ceilings.

The derived application path and CDK qualifier scope read-only IAM metadata. Apply
reads `amb-sandbox-*` Lambda metadata and sealed asset/template receipts without
Lambda mutation, invocation or S3 publication. Runtime creation and mapping
enumeration require regional wildcard resources. Workload identity lifecycle uses
the default directory and agent-name prefix; the IAM service-linked role must
already exist. Encryption discovery is separate from exact-key use, constrained
to S3, the owning account and bootstrap object encryption context. No VPC,
capacity-provider, credential-provider, model/runtime invocation or GitLab trust
is introduced by these profiles; trust/environment setup has a separate owner.

The offline release commissioning owner synthesizes only four named OIDC roles and four matching managed boundaries using explicit account/provider/resource inputs. Its GitHub environment plan is data,not API execution. Policy generation is pure Python; actual CDK synthesis uses the same strict warning/error gate and resource-specific IAM5 dispositions. The CLI creates no providers,environments or role assignments and never fills release approval variables.

The retired GitHub commissioning candidate bound immutable owner/repository subject IDs, but its required private-environment protections were unavailable. Current operational commissioning binds the exact local SSO permission-set role ARN/RoleId instead and emits no GitHub environment or OIDC request. Private operational email configuration remains only in generated review artifacts.

Private-repository releases use the exact local SSO source role to assume one bounded action role at a time. The CLI validates source, packet and plan identities before authentication; SDK clients disable configured endpoint overrides and use only in-memory temporary credentials from the assumed action role. Administrator commissioning and boundary operations use the source SSO session only after exact review/plan approval checks and retain separate journals. They never infer approval from a successful routine action.

Runtime and application publishing refresh the bootstrap bucket encryption and
AWS-managed S3 key metadata against the packet before writing. Apply repeats this
check before execution. Runtime code and newly uploaded objects must report the
reviewed algorithm, exact key ARN and bucket-key setting. Existing application
assets encrypted with AES256 remain reusable after content verification; this
exception does not admit objects encrypted under an unexpected KMS key.
Apply's ChangeSetName condition accepts both the reviewed release name and its
immutable change-set ARN form, matching the actual ExecuteChangeSet parameter.
The three exact stack-resource scopes continue to constrain account and region.

The administrator commissioning assembly now owns the stable runtime execution
role, matching ceiling and runtime-identity service-linked role. All three retain
on stack deletion. Runtime releases synthesize only `AWS::BedrockAgentCore::Runtime`
using that external role; code versions cannot alter IAM. The pure
`infrastructure/runtime_access.py` factory owns the reviewed Nova Lite, guardrail,
signal bucket, code-prefix and KMS scopes. Model or data-scope changes need a new
administrator proposal. Code artifacts remain content-addressed and version pinned.

Operational packet preparation now requires ambient-release-commissioning in both stages. The admin stack owns the fixed runtime role, one stable managed policy attached as both its identity policy and boundary, and the runtime-identity service-linked role; runtime deployment owns only Runtime. Existing operational configuration fields remain unchanged, with runtime role identity derived from account/name and frozen policy scope compared to discovered buckets/encryption. Application preparation seals inputs/admin-review.json beside the exact boundary-only Toolkit proposal. A required admin update is a review artifact, not routine deployment authority: after separately approved admin application, prepare a fresh source-bound packet before routine planning. No preparation path creates the service role or updates IAM.
Routine planning requires a stable administrator snapshot and verifies its live
role identities, trust and policy documents before publication. Runtime templates
contain only the runtime resource, using the fixed external administrator role.
Application planning compares the computed bootstrap boundary against both the
prepared and live template before uploading any asset. A difference requires an
external administrator update and a fresh packet; no routine Toolkit change set
is created. Application IAM deltas are limited to inline policies on the two
exact runtime callers, preserving role trust, attachments and boundaries.

Before planning can pass the existing CloudFormation executor, its prepared
identity, CloudFormation-only trust, three attached source-owned policies and
absence of inline policies or a role boundary must match the reviewed bootstrap
contract. Live authorization capture then verifies the same role and default
policy versions/documents. An executor policy change therefore blocks publication
and change-set creation even if the stack template itself has not changed.
The two exact stack-resource scopes continue to constrain account and region.


Admin snapshot validation now checks the four routine CI identities as well as the runtime ceiling. The committed commissioning configuration supplies the expected action policies and exact local SSO principal trust; the actual managed identity/boundary policy, role attachments, lack of inline policies, physical IDs and exact CloudFormation role/policy properties must match. Capturing a fresh snapshot cannot approve an admin-drifted permission ceiling. Routine source or scope changes that alter these policies require separate admin commissioning before preparing an acceptable packet.

The exact managed-policy property comparison includes CDK's synthesized empty
`Description`; missing, non-empty or additional properties fail rather than being
silently normalized away during live snapshot validation.

Each administrator-owned release/runtime role uses its ceiling managed policy
as both its identity policy and permissions boundary. This preserves the same
permission intersection while removing duplicate inline policy documents, keeping
the commissioning template within the direct CloudFormation upload limit.

Private-repository commissioning uses explicit `authority_mode: local-sso`.
The four bounded action roles trust only the reviewed SSO IAM role through
`sts:AssumeRole`; runtime IAM remains administrator owned. The commissioning
packet records the source role ARN and immutable RoleId. Local preflight must
compare both against a fresh `GetRole` result and stop if the role was replaced.
Schema 3 rejects earlier OIDC commissioning packets and writes a local authority
plan with no GitHub environment requests. Session credentials never enter artifacts.

Release schema3 includes authority={authority_mode,source_role_arn,source_role_id}, derived from the committed local-sso commissioning configuration. Operational application configuration remains unchanged. The profile name is a local CLI selection and is not an artifact authority field. Packet verification requires exact equality to the source authority before checking live-snapshot bindings; old GitHub-mode packets must be prepared again. Current SSO caller and target-role identity checks remain the CLI owner’s responsibility, with credentials kept out of packets. Local authentication does not supply the separate packet/plan/admin approvals.
The local operational CLI reads its authority from committed commissioning
settings and checks packet/plan approval and clean source before authentication.
`--profile` selects the SSO profile (otherwise `AWS_PROFILE`, then `ambient`).
The source session may only identify itself, read the exact source/action role
identities and assume the fixed role for the requested action. The source and
assumed identities must match their expected account, role name and RoleId.
All operational and diagnostic clients use the verified temporary action session;
missing or expired credentials fail without falling back to SSO. Credentials
remain in memory, are never exported, and are discarded when the CLI finishes.
SDK clients and credential-provider clients ignore configured endpoint overrides.
The 3600-second action session is never renewed automatically during a release;
unknown outcomes retain the existing reconciliation requirements.
