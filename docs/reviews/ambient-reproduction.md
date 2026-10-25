# Derived ambient reproduction — 25 October 2026

The complete source import remains verifiable in history; this candidate deliberately repairs and decomposes the derived tree. The [receipt](../evidence/ambient-reproduction.json) hashes tested inputs and local logs. Local results remain provisional until exact-candidate CI and independent reproduction.

| Check | Local result |
| --- | --- |
| Backend, including offline infrastructure assertions | 97 passed |
| Agent, including offline ApplyGuardrail SDK contract | 23 passed; zero skipped |
| Pinned Floci contracts | 12 passed |
| Frontend | lint/build passed; three mocked browser scripts passed |
| Focused independent recovery re-review | 38 passed; original stale-turn finding repaired |
| Python quality | exact root Ruff profile; modules at most 500 lines |

Original source characterisation is retained separately in [the baseline report](ambient-baseline.md). Frontend legacy lint errors were repaired rather than suppressed. Infrastructure decomposition retains 205 resources and logical identities; a provider-scoped cdk-nag suppression corrects the CDK partition rendering without broadening IAM permissions. Three original optional WAF/georestriction warnings remain documented. Decomposition separates UI state/views, API transport, invocation context/results, signal ownership and infrastructure builders.

All executed tests use mocks, synthetic authentication, local emulation or offline synthesis. The inherited live guardrail opt-in test is replaced by schema-valid Stubber request/response assertions. Floci uses real SDK HTTP and persistence with scripted AgentCore responses; local execution uses the verified native binary from the pinned OCI image because this sandbox lacks Docker. CI uses that pinned image as a service.

The first recovery design was rejected for unbounded job fields before integration. Independent review then found late checkpoint replay could overwrite newer results. Fixed-size execution ownership now conditions conversation transactions and atomic status/result/action publication; both unit and Floci regressions cover old interruption after newer completion. Transport/storage errors remain retryable partial-batch failures. Scheduler claims use conditional observed state and paginate due work.

This establishes no live AWS compatibility, IAM enforcement, event-source delivery, deployed authentication, invocation lease, initial message ordering or exactly-once external effects. A crash before a durable result can replay effects. GitLab execution, full AWS reproduction and Kiro are separate future claims. The original scaffold continues to provide useful quality/docs/context gates; it has not been removed merely because source ingestion began.

## Independent reproduction and follow-up

A fresh clone reproduced tree 5833b2ae79ff71354ae123b4fd0822f517a0d67e: root49, backend87, infrastructure10, agent23 and three mocked browser scripts passed. GitHub remote72cc86d has the identical tree; Quality run40149130013 and mocked reproduction run40149053010 passed. The reviewer found inherited build metadata mutating tracked source and reporting unknown locally. The owning Vite plugin now emits into dist, resolves actual Git identity and supports SOURCE_DATE_EPOCH; repeated builds and dev metadata were verified. The next candidate requires new CI.
