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

No AWS credentials, deployment roles, external includes, scheduled deployment or merge automation are supplied. Dependencies are installed into an ephemeral CI job, not the application runtime. An isolated untrusted-change runner must not carry production secrets.

## Pipeline selection and revision semantics

Detached MR jobs use CI_MERGE_REQUEST_DIFF_BASE_SHA and CI_COMMIT_SHA. Default-branch push jobs use CI_COMMIT_BEFORE_SHA and CI_COMMIT_SHA. The documentation checker validates each commit in the range. Rules avoid a second feature-branch push pipeline; tags, manual/API schedules and unrelated events do not start this scaffold.

Merged-result and merge-train pipelines explicitly fail until their synthetic-commit/source-range handling is validated. Ordinary MR success tests the source branch; it does not prove compatibility with a later target branch. Protected exact-revision acceptance and the application integration stage remain separate requirements.

## Verification boundary

Local unit tests exercise the underlying quality tools. YAML parsing is not GitLab schema validation and no GitLab CI run is claimed. The target instance, runner permissions, network, approved registries and protected settings require the activation rehearsal above.

References: [GitLab MR pipelines](https://docs.gitlab.com/ci/pipelines/merge_request_pipelines/), [workflow rules](https://docs.gitlab.com/ci/yaml/workflow/), [coding standards](CODING_STANDARDS.md).

## Maintenance while GitHub is primary

Keep this scaffold current on every tooling, build or gate change, rather than waiting for migration. Compare both CI definitions for command coverage and dependency/version pins. Differences in triggers and base/head variables are intentional and documented; omissions of required checks are not. Record GitLab CI Lint and runner validation separately from GitHub results.

## Delivery adapter sequence

Pre-PoC GitHub bootstrapping uses gh. The GitLab PoC uses glab for MR/pipeline/review operations. Native Git handles repository transport and branches in both phases. This is a separate application adapter from the CI configuration above; no working adapter is claimed yet. See [ADR 0010](adr/0010-git-provider-cli.md).

The ambient-mocked job uses the same pinned Floci image and pytest contracts as GitHub. Its internal service alias is floci rather than loopback; the test SDK guard accepts only those explicit local/CI destinations. Service-container logs depend on the installed runner; JUnit is retained. No live AWS credentials or integration tests are used. Target GitLab execution remains unverified.

## Ambient source verification parity

The Ambient mocked GitHub workflow and GitLab adapter both run three independent
checks: the existing Floci contract job; source backend contracts, offline CDK
assertions and agent tests; and frontend `npm ci`, lint and production build.
Source tests use Python 3.11.14 and `config/ambient-python.lock`. Backend and agent
suites execute in separate pytest processes so parser boto3 stubs cannot leak into
agent or CDK tests. The guardrail SDK contract uses botocore Stubber and explicit dummy credentials; the inherited live test has been replaced in the derived source. Fixed dummy credentials, null SDK config files,
disabled metadata discovery and a closed loopback SDK endpoint prevent ambient
AWS credentials/configuration discovery or live SDK calls in the source job.
These checks establish mocked/emulated behavior, not deployed AWS behavior.

Both adapters select Node 22.14.0. GitHub uses the pinned setup-node action;
GitLab's Python image bootstraps the versioned official Node archive and verifies
it against the release's HTTPS-served checksums. That checksum source is not a
repository-pinned digest. The GitLab frontend image has an exact version tag,
without an immutable image digest. Bootstrap inputs and runner packages are not
fully hermetic. JUnit source reports and frontend builds are retained for 14 days;
GitLab also publishes the JUnit reports to its test UI. Existing Floci image,
contract commands, and capture behavior are preserved.

Local validation covers YAML parsing, embedded Bash syntax and equality of the
existing Floci job definitions. GitHub execution, GitLab CI Lint and runner
execution of these additions remain unverified until their respective CI runs.
