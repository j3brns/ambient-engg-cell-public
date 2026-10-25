# 0015: Own the maintained application as an installed package

Date: 25 October 2026 · Status: Accepted; evidence governed by phase R gates

## Decision

In the context of **the merged, decomposed ambient baseline**, facing **runtime code still treated as an upstream snapshot and SDK effects mixed with deterministic decisions**, we decided to **maintain one installed ambient_cell package with a standard-library-only domain, explicit job-effect ports, AWS composition and a separate framework-agent implementation**, to achieve **testable policy, inspectable effects and deployable package ownership**, accepting **a coordinated path/import/packaging migration and fresh candidate verification**.

## Alternatives and consequences

More file splitting would leave accidental flat-module imports and empty root packaging. Rebuilding the application would lose verified baseline behaviour. Keeping an executable upstream copy would create two owners. The original pin and full import remain reachable in Git; MIT-0 notices ship in wheels and generated agent source artifacts.

Domain decisions cover scheduling, signal matching, response decoding and checkpoint identity/validation. JobWorker receives only the used Jobs, Conversations, Checkpoints, Runtime and clock ports; Lambda dispatch composes AWS adapters. Platform and framework-agent implementations cannot import each other. This does not introduce a generic workflow engine or replace the later Step Functions design.

The frontend and infrastructure have root delivery surfaces; CDK assets contain the installed-package source layout. AgentCore source artifacts derive dependency metadata from the single root manifest; the container uses the root lock. Explicit configuration supports installed startup outside the checkout. No sys.path compatibility layer, editable-only deployment or legacy runtime copy remains. Historical import tooling is retired after its purpose is fulfilled.

**Verify:** unchanged API/storage/queue contracts; resource identities/IAM; installed-wheel imports and entrypoints outside checkout with SDK network denied; actual maintained-source UBS, Ruff, native frontend lint/format/build; negative dependency-boundary checks; independent clean reproduction and exact-candidate CI. All runtime tests remain mocked/emulated. Docker image construction is a build check, not live AWS proof. Kiro and G6 remain separate.

## Defects exposed by the new gates

Cold installed imports exposed eager STS and an agent import-order cycle; composition and package initialization were repaired at their owners. Source scanning exposed an unbounded CloudFormation HTTP response and a calculator builtin pow bypass of SimpleEval's exponent limit; bounded operations preserve the documented contracts. Malformed client JSON is rejected as input rather than an infrastructure failure. The installed SDK exposes /ping, so the image healthcheck now uses that real endpoint. The image smoke runs with networking disabled; none of these changes invokes AWS or adds Kiro.

Queue execution requires a valid message identity throughout; the unused legacy direct-execution path without checkpoints or conditional ownership is removed, along with its dead effect ports. It was a private helper convention, not a retained application capability. Cached duplicate API admission must not mutate newer job state or append a human turn before idempotency admission.

API admission uses the explicit logical cache prefix job-enqueue-v1, rather than Powertools’ default Python-module/function prefix. This prevents future package moves from silently changing request identity. The short-lived admission cache intentionally changes namespace in this unreleased derivative; an existing deployment must drain its 300-second cache before cutover. Durable job-result checkpoint keys and wire/storage record shapes remain unchanged. This is not a legacy import-prefix shim.


## Example tool replacement — 25 October 2026

The owner chose to retire the calculator instead of adding a process-resource sandbox to an example tool. Replace it with deterministic, bounded text metadata using only the standard library. Remove calculator code, tests, configuration and SimpleEval; migrate factory/import callers with no compatibility alias. This explicitly supersedes the calculator hardening direction recorded in the unmerged maintenance branch history. Keep ask_human and S3 tools unchanged. Verify real configured tool invocation, invalid inputs and installed packaging.
