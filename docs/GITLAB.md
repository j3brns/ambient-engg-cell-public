# GitLab repository scaffold

Status: configuration prepared and locally checked; not rehearsed on your on-premises GitLab or runner. The application GitLab adapter is not implemented by this scaffold.

## What is included

- Root .gitlab-ci.yml: engineering-quality pipeline for detached merge requests and pushes to the default branch.
- .gitlab/merge_request_templates/Default.md: problem, outcomes, exact-revision evidence and review.
- .gitlab/issue_templates/Engineering.md: optional work intake; it does not make GitLab the required queue.

The existing GitHub workflow remains available while this repository is developed on GitHub. CI uses the same Ruff, Make, test, size and knowledge commands; documentation is checked against committed revisions rather than a developer's index. The Python image is pinned by a verified manifest digest. The runner and bootstrap have not been rehearsed on the target instance; apt prerequisites remain mutable.

## Activate on the target instance

1. Import or mirror the intended repository into your GitLab project; do not change the existing GitHub origin merely to test this scaffold.
2. Provide a container-capable runner that can pull python:3.11.14-bookworm and obtain pinned uv 0.11.33 and the locked development dependencies. The job checks Python, Git and Make availability before running. Use approved internal image/package mirrors and corporate CA trust where required.
3. Validate the YAML with the installed instance's CI Lint, then run a detached MR pipeline and default-branch pipeline. Confirm complete history is fetched and documentation range selection works, including an initial all-zero before SHA.
4. Configure branch protection and required successful pipelines. Prevent routine agents from merging or bypassing protected settings. Review edition/version-specific approval capabilities before claiming enforcement.
5. Revalidate the pinned image digest and record the runner/toolchain evidence before production acceptance. No internal registry or hostname is invented here.

No static AWS credentials, deploy/destroy roles, external includes, scheduled deployment or merge automation are supplied. Optional smoke OIDC commissioning is described below. Dependencies are installed into an ephemeral CI job, not the application runtime. An isolated untrusted-change runner must not carry production secrets.

## Pipeline selection and revision semantics

Detached MR jobs use CI_MERGE_REQUEST_DIFF_BASE_SHA and CI_COMMIT_SHA. Default-branch push jobs use CI_COMMIT_BEFORE_SHA and CI_COMMIT_SHA. The documentation checker validates each commit in the range. Rules avoid a second feature-branch push pipeline; an explicitly selected default-branch web smoke pipeline is also supported; tags, API schedules and unrelated events do not start this scaffold.

Merged-result and merge-train pipelines explicitly fail until their synthetic-commit/source-range handling is validated. Ordinary MR success tests the source branch; it does not prove compatibility with a later target branch. Protected exact-revision acceptance and the application integration stage remain separate requirements.

## Verification boundary

The personal AWS sandbox identity-only probe remains a GitHub commissioning step. Optional smoke jobs in both providers call STS and share the HTTP harness, but GitLab OIDC trust has not been commissioned or tested. Common mocked checks remain credential-free. GitHub Pages tar packaging uses a directly pinned artifact uploader to satisfy full-SHA enforcement; GitLab retains its native site artifact and Pages publication path.

Local unit tests exercise the underlying quality tools. YAML parsing is not GitLab schema validation and no GitLab CI run is claimed. The target instance, runner permissions, network, approved registries and protected settings require the activation rehearsal above.

References: [GitLab MR pipelines](https://docs.gitlab.com/ci/pipelines/merge_request_pipelines/), [workflow rules](https://docs.gitlab.com/ci/yaml/workflow/), [coding standards](CODING_STANDARDS.md).

## Maintenance while GitHub is primary

Keep this scaffold current on every tooling, build or gate change, rather than waiting for migration. Compare both CI definitions for command coverage and dependency/version pins. Differences in triggers and base/head variables are intentional and documented; omissions of required checks are not. Record GitLab CI Lint and runner validation separately from GitHub results.

## Delivery adapter sequence

Pre-PoC GitHub bootstrapping uses gh. The GitLab PoC uses glab for MR/pipeline/review operations. Native Git handles repository transport and branches in both phases. This is a separate application adapter from the CI configuration above; no working adapter is claimed yet. See [ADR 0010](adr/0010-git-provider-cli.md).

The ambient-mocked job uses the same pinned Floci image and pytest contracts as GitHub. Its internal service alias is floci rather than loopback; the test SDK guard accepts only those explicit local/CI destinations. Service-container logs depend on the installed runner; JUnit is retained. No live AWS credentials or integration tests are used. Target GitLab execution remains unverified.

## Maintained application parity

Both adapters use root uv.lock and installed non-editable application packages. Runtime verification calls make runtime-check: platform, infrastructure and agent suites run separately, coverage and JUnit are retained, and installed entrypoints are cold-imported outside checkout with SDK HTTP denied. Floci uses the same immutable image and make contract-check. Frontend jobs use root frontend, pinned native formatter/linter/build and four mocked browser scripts.

The image-build job uses the same agent/Dockerfile and example configuration, with no AWS invocation. GitLab requires a disposable dedicated runner with access to a Docker daemon; this is not supplied or proven by the YAML. Do not attach an untrusted job to a shared production Docker socket. No AWS identity, production credentials or deployment role is required. The CLI image has an exact version tag; its digest and target-runner support remain activation checks.

GitHub selects Node22.14.0 with the pinned setup action; GitLab source verification bootstraps the official versioned archive and checks the HTTPS-served release checksum. The Node frontend image is version-tagged. Bootstrap and runner inputs are not fully hermetic. GitHub retains emulator logs/image identity; GitLab service logs depend on the installed runner. YAML parsing and local command checks are not GitLab CI Lint or target-provider execution proof.

## Documentation publication

GitHub and GitLab invoke `make docs-site` to stage selected canonical documents, build Zensical and verify output. Documentation jobs retain `site/` for review. Pages deployment is disabled until `DOCS_PAGES_ENABLED=true` is set after checking site visibility and access controls. On GitHub, configure Pages to use Actions; on GitLab, verify the installed version supports `pages.publish: site`, Pages is enabled, the runner can obtain locked packages, and the intended access policy works. Provider URLs and repository links must match the deployment. No GitLab Pages execution is claimed here. See ADR0016.

Runtime maintenance adds real signal/queue/capacity regressions and retained-data/monitoring synthesis checks through the existing common commands in both adapters. No live AWS execution or alert rehearsal is claimed for GitLab. The GitHub-only Pages job now skips private repositories; GitLab Pages keeps its native access-policy activation gate and remains unverified on the target instance.

## AWS smoke and delivery roles

The optional aws-sandbox-smoke job invokes the same scripts/check_deployment.py as GitHub. Start a web pipeline on the protected default branch with AWS_SANDBOX_SMOKE=true, then manually start the job. It uses a GitLab-issued ID token with sts.amazonaws.com audience and a dedicated ambient-gitlab-smoke role via AWS_SMOKE_ROLE_ARN. Set AWS_REGION=us-east-1. Configure protected environment ambient-sandbox-smoke and any supported deployment approvals (the job uses action:start to create a deployment record), protected variables and target-specific OIDC issuer/project/ref conditions before activation. GitHub trust cannot be reused for GitLab. Self-managed issuer discovery/JWKS reachability and installed GitLab support must be verified by the account owner; no GitLab trust has been created here.

Deploy, smoke and destroy require distinct roles for each provider. Smoke receives only cloudformation:DescribeStacks on arn:aws:cloudformation:us-east-1:619827396949:stack/amb-sandbox-MultiAgent/*; STS caller identity needs no additional allow. Do not grant deployment, deletion, IAM mutation or model access. Deploy and destroy workflow definitions are now prepared, but not commissioned: review their CDK assume-role paths, CloudFormation execution authority and application permissions before enabling them. Separate role names alone do not enforce separation. Protect manual delivery environments; target edition approval support must be checked.

The web smoke pipeline runs only the smoke job; existing source checks remain on MR/push pipelines, avoiding invalid all-zero web revision ranges and unintended Pages publication. No Cognito token is stored in CI. Authenticated checks are skipped and the harness exits nonzero until run locally with a temporary session. Reports contain outcomes, not response bodies or credentials. This is prepared parity, not GitLab execution evidence; CI Lint, runner and live OIDC remain open.

GitHub smoke selects a separate ambient-sandbox-smoke environment. Scope its role trust to that environment subject; the existing deploy role must continue to trust only ambient-sandbox. For GitLab, restrict role trust using supported environment claims or a reviewed custom subject that distinguishes smoke from deploy/destroy; a shared default project/ref subject alone does not separate authority. Do not activate delivery until the installed instance and AWS trust enforce that distinction.

## Manual sandbox delivery

Default-branch web pipelines with AWS_SANDBOX_ACTION=prepare/deploy/destroy select only delivery jobs. sandbox-prepare is manual and credential-free; deploy pipelines prepare first and consume that same pipeline artifact via needs. Review its printed digest and set SANDBOX_APPROVED_ASSEMBLY_SHA256 in the protected deployment environment before starting manual sandbox-deploy. Configure AWS_ACCOUNT_ID, SANDBOX_TEST_EMAIL, AWS_REGION, action-specific AWS_ROLE_ARN or AWS_DESTROY_ROLE_ARN and SANDBOX_IAM_REVIEWED as described in RUNBOOK.md. Destroy requires SANDBOX_DESTROY_CONFIRMATION=DELETE amb-sandbox 619827396949. GitLab roles are ambient-gitlab-deploy and ambient-gitlab-destroy with distinct environment-bound subjects; do not reuse GitHub trust or a common project/ref-only subject for all authorities.

The common delivery template obtains the existing checked Node22.14.0 archive, locked Python extras and the same pinned CDK CLI as GitHub. Its resource_group serialises this project only; select a single active delivery provider. Target CI Lint, artifact transfer/modes, runner network, OIDC environment distinctions and protected approval enforcement remain untested. No GitLab AWS deployment is claimed.

Target configuration is injected: AWS_ACCOUNT_ID supplies the expected12-digit account; AWS_ROLE_ARN, AWS_SMOKE_ROLE_ARN and AWS_DESTROY_ROLE_ARN select the isolated caller identities. CDK_DEPLOY_ROLE_ARN and CDK_EXECUTION_ROLE_ARN name the reviewed delegated roles. Put these in the appropriate protected environment/provider variables; preparation needs AWS_ACCOUNT_ID and SANDBOX_TEST_EMAIL at repository/project scope. Workflow source and shared checks contain no literal target account or caller role names. Keep account/role values out of committed config; do not replace them with CI secrets pretending they are authentication credentials. Existing policy examples above describe prior commissioning, not workflow constants.

Frontend security scanning now invokes npm audit --audit-level=moderate in both provider adapters and the shared preparation command. Delegated CDK role bindings must match the sealed manifest. Target GitLab execution and protected-variable commissioning remain unverified.

Bootstrap review is a provider-neutral offline Python command, not an additional GitHub-only commissioning path. Explicit caller ARNs can include already-created GitLab deployment roles after target OIDC trust commissioning. No GitLab bootstrap or IAM execution job is enabled.

Boundary commissioning uses APPLICATION_PERMISSIONS_BOUNDARY_ARN in the protected preparation/deployment configuration. sandbox-prepare uses environment action:prepare without ID tokens, forwards the existing deploy role ARN only as a review input and retains dist/bootstrap-review beside the assembly. GitHub supplies the identical shared command/artifact, with contents:read only in prepare. Both adapters now use python -m scripts.sandbox_delivery. Provider-local delivery locks and target OIDC/approval/variable-resolution acceptance remain as previously documented; no bootstrap/apply job was added.


Failure reporting uses the same scripts.sandbox_reporting owner in both adapters. The common GitLab before_script initializes an incomplete receipt before installing dependencies, and after_script records CI_JOB_STATUS while preserving the actual operation result. Each job sets its concrete SANDBOX_OPERATION, so the prepare job in a deploy pipeline records prepare, not deploy. Preparation, deployment and destruction retain sandbox JSON with artifacts:when:always; GitHub uses always() finalization/upload steps, including preparation. Authentication checkpoints precede credential setup. The separate verification receipt cannot mask a failed sign-in with a successful deployment result. Runner loss, checkout failure, hard timeouts and failed artifact upload may still prevent evidence retention and remain visibly unverified. Local shell/receipt tests are provisional; target GitLab CI Lint, after_script cancellation behavior and runner/OIDC execution remain activation gates. No diagnostic or provisioning permissions are added by these adapters.


Operational features use the separate review_agent_features seal/verification contract and reviewed UPDATE procedure in RUNBOOK,not either provider's first-creation no-agent sandbox job. GitHub/GitLab continue calling the same closed rehearsal CLI; this change adds no automatically executable live-agent CI job,extra OIDC trust or provisioning grant. Runtime/application code artifacts and operator changes require their own source/digest/approval receipts; target GitLab live execution remains unverified.


## Operational runtime and application release

The additive `operational-prepare`, `operational-plan`, `operational-apply` and `operational-verify` jobs call the shared `scripts.operational_release` CLI. Start a default-branch web pipeline with `OPERATIONAL_RELEASE=true` and `OPERATIONAL_STAGE=runtime` or `application`. Each manual job consumes the preceding job's artifacts from that same pipeline and source revision. Complete runtime commissioning before preparing the application stage in a new pipeline. Existing first-create sandbox jobs retain their existing interface; do not select a sandbox action in an operational pipeline.

Configure and protect the eight `ambient-operational-<runtime|application>-<prepare|plan|apply|verify>` environments. Configure distinct `OPERATIONAL_READ_ROLE_ARN`, `OPERATIONAL_PLAN_ROLE_ARN`, `OPERATIONAL_APPLY_ROLE_ARN` and `OPERATIONAL_VERIFY_ROLE_ARN` identities and corresponding environment-bound OIDC trust. Preparation uses the read identity for snapshots; plan has narrowly reviewed asset/change-set authority; apply has reviewed execution authority; verify is read-only by default. The adapters create neither roles nor IAM policies. Protected, environment-scoped `OPERATIONAL_APPROVED_PACKET_SHA256` and `OPERATIONAL_APPROVED_PLAN_SHA256` carry reviewed approvals, never dispatch inputs. Supply credential-free `OPERATIONAL_CONFIG_JSON` for preparation and the configured `AWS_ACCOUNT_ID`; the shared CLI validates all configuration and fixes the region to us-east-1.

GitHub's `Agent operational release` workflow provides the same stage/action sequence. Its artifact run ID must identify a completed run of that workflow on main at the current source revision, with conclusion success, failure or cancelled. Failed or interrupted planning/apply attempts can therefore supply retained artifacts for reconciliation; a run conclusion never replaces packet or plan approval. Missing or invalid packet/plan artifacts still fail before authentication. For an interrupted GitLab plan/apply attempt, set `OPERATIONAL_RESUME_JOB_ID` to that attempt’s artifact-bearing job and `OPERATIONAL_RESUME_ACTION` to plan, apply or verify in a new default-branch web pipeline (or supply the resume job ID when retrying the existing action). Resume pipelines offer only the selected manual action and remove its upstream `needs` dependency; normal pipelines retain the prepare/plan/apply/verify chain. The transport restores that attempt’s packet, plan and transaction state before validation/authentication. Unknown cloud state still remains incomplete. Both providers validate the packet, source and applicable plan digest before authentication. Both use `ambient-sandbox-delivery` to serialize with the existing sandbox workflow within their own provider; this does not coordinate simultaneous GitHub/GitLab execution. Use only one active delivery provider.

Initial operation evidence is written before dependency installation, finalized on failure where the runner remains available, and always selected for artifact retention. GitHub transports the packet/plan separately from the operation report so old reports cannot replace the current attempt; GitLab starts the current receipt after automatic predecessor-artifact download. Transport files live under `dist/operational-release`, while the report is `dist/verification/operational-release.json`. Configuration may contain approved operational email addresses, so retain artifact access controls. Private JWTs, credentials and token files are not artifacts; CI does not enable authenticated or model-invoking smoke. Missing authenticated acceptance remains incomplete.

Local tests exercise action-specific role selection and rejection of missing identities, rejection before GitLab credential setup, manual artifact dependencies, ordering and failure-retention wiring. YAML parsing and these tests do not prove target CI Lint, environment approval enforcement, OIDC trust, runner cancellation behavior or live execution. Runner loss, checkout failure and hard timeouts may prevent report upload and remain unverified outcomes. Review and commission these provider controls separately before using plan or apply.


Resume transport uses the current project's numeric job-artifact endpoint and the `JOB-TOKEN` header, as documented by [GitLab’s artifact API](https://docs.gitlab.com/api/job_artifacts/). `scripts.release_transport` permits HTTPS only and removes that header before cross-origin CDN redirects. It never prints request headers, signed URLs or provider exceptions. The token is never written to disk. Downloads are limited to256MiB; ZIP inventories to10,000 entries/512MiB expanded. Only `dist/operational-release/` is restored through a fresh staging directory; absolute/traversal paths, symlinks, duplicate names, encrypted entries and filesystem collisions fail before replacing existing inputs. Other regular artifact paths, including old operation reports, are ignored. The current attempt's report is retained separately.

Default [job-token API access](https://docs.gitlab.com/ci/jobs/ci_job_token/) allows artifact downloads but only the current-job `GET /job` metadata endpoint, not arbitrary prior-job metadata. The transport therefore does not claim prior job branch/status verification. Same-project endpoint selection restricts retrieval; exact checked-out source/stage, protected packet/plan hashes and live cloud reconciliation remain mandatory authority checks after restoration. Artifacts and journals cannot approve themselves. Missing/expired artifacts or unavailable job-token downloads fail closed before AWS credentials. Target GitLab edition/token permissions, `rules:needs` support and runner execution remain commissioning gates; no personal access token fallback is added.


## GitHub commissioning selection —27 October2026

The owner selected GitHub only for initial AWS commissioning. The checked-in commissioning generator emits four GitHub action roles and eight exact environment subjects; no GitLab provider, project trust or IAM access is proposed. The GitLab adapter remains source-tested and disabled for AWS until its issuer/project and protections receive a separate review. The existing GitHub provider and legacy deployment-role trust are preserved.

The actual new policies and request bodies are generated by scripts.release_commissioning from config/operational-commissioning.json; RUNBOOK owns approval/execution order. Plan/apply environment reviewers are j3brns (numeric ID145933556), with main-only branch restrictions; no release approval hashes are prefilled. The sole collaborator can approve their own dispatch. Administrator bypass must be disabled/read back in the environment protection settings before active role variables are published. Routine roles now explicitly deny IAM administration and cannot change toolkit/admin stacks. Fixed runtime IAM and all ceilings are administrator-owned; the passed application executor must retain source-defined immutable-boundary denies. Application-role identity and resource-policy deployment remains bounded deployment authority.

Routine packets now use schema2 and require the admin commissioning stack,SLR and source-exact CI/runtime ceilings. Both adapters invoke the same hardened owner; neither can execute a toolkit boundary proposal. The boundary export is a separate administrator action and requires new application preparation after execution. GitLab AWS trust remains disabled.


### Current GitHub private-repository constraint

The repository was observed private on27 October2026. GitHub rejected the approved protected environment configuration with HTTP422 on the current plan. The temporary empty environment was removed; no operational environment or new AWS role was left behind. Required reviewers on a private repository are subject to [GitHub plan availability](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments). The legacy environment's displayed branch rule is not proof of current enforcement. Do not commission OIDC roles or weaken review controls as a workaround; the owner is choosing the deployment path.
