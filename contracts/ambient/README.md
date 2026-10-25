# Ambient mocked contracts

All tests use mocks or local emulation. No AWS account, secrets, OIDC role or deployment is needed. Source baseline: 7b9e0f1b7d45ac4c704e6f40090d029323e43c79.

Run separately from checks/platform: those tests intentionally replace boto3 with unit doubles. Install the maintained root package with `uv sync --locked --extra dev --extra platform --no-editable`; uv.lock owns the test/SDK pins. Start Floci with `docker compose -f contracts/ambient/compose.yaml up -d`; the compose file pins the verified Floci 2.3.0 OCI index digest and binds the published port to loopback. Always stop it with `docker compose -f contracts/ambient/compose.yaml down` after testing.

Set AWS_ACCESS_KEY_ID=test, AWS_SECRET_ACCESS_KEY=test, AWS_DEFAULT_REGION=us-east-1, AWS_EC2_METADATA_DISABLED=true, AWS_CONFIG_FILE=/dev/null and AWS_SHARED_CREDENTIALS_FILE=/dev/null. Wait with a bounded deadline for `boto3.client("dynamodb", endpoint_url="http://127.0.0.1:4566").list_tables()` before running `PYTHONPATH=src python -m pytest contracts/ambient -ra --junitxml=dist/ambient/floci.xml`. FLOCI_ENDPOINT defaults to loopback; GitLab uses the exact internal service alias floci. Arbitrary external endpoints are rejected.

Boto3 and Powertools are real; AgentCore responses and transport exceptions are scripted. An SDK egress guard restricts requests to the configured emulator. Contracts exercise persistence, conditional writes, request shapes and manual handler dispatch. They do not establish Lambda event-source polling, managed SQS delivery/ACK/DLQ behaviour, IAM enforcement, AgentCore execution or model quality.

The integrated local candidate passes 12 contracts, including known-result recovery after status failure and old interrupted delivery after newer completion. No expected-failure markers hide the worker or scheduler bugs. CI retains JUnit, emulator logs and image identity; target GitLab execution remains unverified.

Application imports resolve through the installed `ambient_cell` package (or explicit `PYTHONPATH=src`). No fixture adds legacy directories to `sys.path`. The worker composes real storage effects with an explicitly supplied scripted AgentCore runtime.
