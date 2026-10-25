# Original pinned baseline characterisation

This report describes the unmodified source at 7b9e0f1. Later derived-source results belong to the reproduction receipt; original failures remain visible here. Commands and scratch paths below identify the original execution environment, not durable artefact locations. All executed tests used mocks or offline synthesis.

# AMB-02 baseline characterisation

Baseline: `7b9e0f1b7d45ac4c704e6f40090d029323e43c79` (detached HEAD), cloned from `/tmp/ambient-review` into isolated `/tmp/ambient-characterise`. No application fixes made. Tracked tree clean after restoring the build-generated `frontend/public/version.json` timestamp. All baseline tests mocked/fake; no live AWS calls or deployments requested or performed. Commands used dummy credentials, `AWS_EC2_METADATA_DISABLED=true`, and `GUARDRAIL_INTEGRATION` unset.

## Environment and dependency setup

- Host Python 3.12.14; uv 0.13.4; isolated uv `.venv` Python 3.12.11.
- Node v24.22.1; npm 11.9.0.
- `uv venv .venv && uv pip install --python .venv/bin/python -r backend/requirements-dev.txt -r agent/requirements-dev.txt`: success; 124 packages resolved/installed. No lockfile provided for Python; this characterises current resolution, not historic deployed versions.
- Selected installed versions: pytest 8.4.2, boto3/botocore 1.43.118, aws-cdk-lib 2.274.0, cdk-nag 2.38.2, constructs 10.8.1, bedrock-agentcore 1.23.0, deepagents 0.3.9, langchain 1.4.7, langchain-core 1.7.0, langchain-aws 1.2.1, langgraph 1.2.17, aws-lambda-powertools 3.37.0.
- `cd frontend && npm ci`: success, 603 packages. Log `/tmp/ambient-characterise-npm-install.log`. TypeScript 5.9.3, Vite 7.3.6, ESLint 9.39.4.

## Executed checks

Each Python command used prefix `env -u GUARDRAIL_INTEGRATION AWS_EC2_METADATA_DISABLED=true AWS_ACCESS_KEY_ID=testing AWS_SECRET_ACCESS_KEY=testing AWS_DEFAULT_REGION=us-east-1`.

| Check | Command | Result | Evidence |
|---|---|---|---|
| Backend contracts | From backend: `../.venv/bin/python -m pytest tests -ra` | 12 passed, 0 failed, 0 skipped; 0.13s | `/tmp/ambient-characterise-backend-tests.log` |
| Agent | From agent: `../.venv/bin/python -m pytest tests -ra` | 10 passed, 1 skipped, 0 failed; 0.63s; 1 third-party Pydantic deprecation warning | `/tmp/ambient-characterise-agent-tests.log` |
| Frontend build | From frontend: `npm run build` | Passed; 3500 modules transformed; Vite build 7.63s | `/tmp/ambient-characterise-build.log` |
| Default frontend lint | From frontend: `npm run lint` | Exit 2: ESLint 9 cannot find flat `eslint.config.*`; repository has `.eslintrc.cjs` | `/tmp/ambient-characterise-lint.log` |
| Legacy lint diagnostic | From frontend: `ESLINT_USE_FLAT_CONFIG=false npm run lint` | Exit 1: 85 problems (81 errors, 4 warnings), mostly explicit any / unused variables, plus hooks warnings; 1 auto-fixable error | `/tmp/ambient-characterise-legacy-lint.log` |
| Infrastructure synthesis | See below | Exit 0; two templates; offline context complete | `/tmp/ambient-characterise-synth.log`, `/tmp/ambient-characterise-cdk-out` |

Initial combined command from repo root (`.venv/bin/python -m pytest backend/tests agent/tests -ra`) failed collection with `ModuleNotFoundError: tests.contracts`, because both test trees use a `tests` package and root discovery chose agent config. This is a runner/discovery limitation; separate suite runs above pass without source edits. Evidence `/tmp/ambient-characterise-pytest.log`.

Agent live guardrail integration test explicitly skipped at test_guardrail_blocks_payload_integration.py:81 because GUARDRAIL_INTEGRATION is unset. The skip is intentional and must remain so for this offline baseline.

Build warnings: JS bundle 1,692.38 kB (gzip 480.52 kB), CSS 1,340.00 kB (gzip 248.60 kB), Vite >500 kB chunk warning. `prebuild` rewrites public/version.json timestamp/hash; that tracked file was restored after build. No frontend test runner/test script exists in package.json.

## Offline infrastructure synthesis

Only ignored local config copied: `cp config.example.yml config.yml` within isolated backend clone. Frontend build supplied local dist assets. Ran:

```sh
env AWS_EC2_METADATA_DISABLED=true AWS_ACCESS_KEY_ID=testing AWS_SECRET_ACCESS_KEY=testing AWS_DEFAULT_REGION=us-east-1 CDK_DEFAULT_REGION=us-east-1 CDK_DEFAULT_ACCOUNT=111111111111 CDK_OUTDIR=/tmp/ambient-characterise-cdk-out ../.venv/bin/python app.py
```

Direct CDK application synthesis avoids deployment/CLI account lookup. Cloud assembly manifest `missing` is empty. Generated base stack has 9 resources; MultiAgent stack has 196 resources. CloudFormation validation report conclusion `success`, no violations (contains suppressed deprecation warnings).

cdk-nag CSVs show base: 7 compliant. MultiAgent: 107 compliant, 66 suppressed, 4 non-compliant. Three are Warning level: APIG3 (API WAF association), CFR1 (CloudFront geo restrictions), CFR2 (CloudFront WAF). One is Error level: IAM5 on CDK BucketDeployment custom resource policy wildcard permissions. **Synth exit 0 does not mean all nag checks pass**; no CDK CLI error gate was exercised. No credentials, AWS resource state or deployment behavior validated.

## Retained capabilities inspected

- React routes: workflows, agents, jobs, signals, standalone chat and chat thread; home redirects to workflows. UI Cloudscape, React Query, Cognito Amplify authentication.
- Backend Lambda modules: agent registration/management; jobs management; job API + SQS worker execution; conversation storage/management; standalone chat management/execution; ambient signal registration/processing; scheduler; metrics and owner authorization.
- Synth confirms Cognito user/identity pools, SNS alerts, six DynamoDB tables, three SQS queues, 12 Lambda functions (including helpers), REST API (39 methods), CloudFront distribution, S3 assets/uploads/logging, Bedrock Guardrail and GuardrailVersion, EventBridge scheduler rule, SSM endpoint parameter.
- Agent config/core: LangChain/LangGraph Bedrock agent; calculator; ask_human; S3 list/read; per-session caches and execution loop/circuit controls; guardrail wiring fail-closed unless explicit development opt-out; untrusted file/signal content tags; ask_human terminates graph turn.
- Contract tests cover completed/interrupted/error/invalid response parser cases (9) and invocation session-ID normalization (3). Agent tests cover ask_human graph stop (1), guardrail configuration/opt-out and untrusted tagging (9); the actual deployed Bedrock filter test is skipped (1).

## Evidence limits

Passing tests establish parser behavior, graph interruption with a scripted fake model, local guardrail argument resolution and delimiters. They do not prove model adherence, AWS Bedrock filter blocking, IAM correctness, event delivery, database concurrency, frontend interaction behavior, live auth, runtime packaging/deployment or end-to-end jobs/chat/signals. Infrastructure synthesis is static local generation with dummy account/region. No application behavior was changed to make checks pass.
