# 0013: Reproduce through mocks and local AWS emulation

Date: 25 October 2026 · Status: Accepted

## Decision

In the context of **characterising and extracting the ambient baseline**, facing **the requirement that all tests are mocked**, we decided to **use isolated unit doubles, offline CDK synthesis and pinned Floci contracts with a scripted AgentCore client**, to achieve **repeatable failure and recovery evidence without live AWS calls**, accepting **that IAM enforcement, managed event delivery and deployed service compatibility remain unverified**.

## Alternatives and consequences

The inherited live guardrail integration test is replaced by an offline SDK request/response contract in the derived source; the immutable source import retains the original. Dummy credentials, disabled metadata and emulator endpoint restrictions prevent tests from discovering a real AWS account. Floci exercises actual SDK HTTP requests and local storage semantics; it does not establish AWS compatibility. Frontend checks use synthetic configuration and API responses. Local native execution and CI containers use the same pinned Floci release; their environments are recorded separately.

**Verify:** backend and agent suites run separately; frontend lint/build; offline infrastructure assertions; Floci contracts cover conditional writes, retries, partial batch failure and conversation recovery. Retain counts, skipped tests and limitations. No deployment is authorised by a passing mocked test.
