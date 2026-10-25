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

Deploy, smoke and destroy require distinct roles for each provider. Smoke receives only cloudformation:DescribeStacks on arn:aws:cloudformation:us-east-1:619827396949:stack/amb-sandbox-MultiAgent/*; STS caller identity needs no additional allow. Do not grant deployment, deletion, IAM mutation or model access. Deploy and destroy remain unimplemented live workflows: review their CDK assume-role paths, CloudFormation execution authority and application permissions before enabling them. Separate role names alone do not enforce separation. Protect manual delivery environments; target edition approval support must be checked.

The web smoke pipeline runs only the smoke job; existing source checks remain on MR/push pipelines, avoiding invalid all-zero web revision ranges and unintended Pages publication. No Cognito token is stored in CI. Authenticated checks are skipped and the harness exits nonzero until run locally with a temporary session. Reports contain outcomes, not response bodies or credentials. This is prepared parity, not GitLab execution evidence; CI Lint, runner and live OIDC remain open.

GitHub smoke selects a separate ambient-sandbox-smoke environment. Scope its role trust to that environment subject; the existing deploy role must continue to trust only ambient-sandbox. For GitLab, restrict role trust using supported environment claims or a reviewed custom subject that distinguishes smoke from deploy/destroy; a shared default project/ref subject alone does not separate authority. Do not activate delivery until the installed instance and AWS trust enforce that distinction.
