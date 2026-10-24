# Architecture decision records

These records explain the selected methods, alternatives and consequences. Accepted design does not mean deployed or verified. Changes that supersede a decision require a new ADR and updates to the owning design documentation.

| ADR | Decision | State |
| --- | --- | --- |
| [0001](0001-ambient-foundation.md) | Derive from the AWS ambient sample | Accepted for implementation; source import pending |
| [0002](0002-durable-progression.md) | Step Functions owns durable progression | Accepted design; live integration pending |
| [0003](0003-concurrent-isolation.md) | Separate AgentCore sessions and independent clones | Accepted design; concurrency spike pending |
| [0004](0004-exact-revision-acceptance.md) | Protected GitLab checks govern change acceptance | Accepted design; adapter pending |
| [0005](0005-access-phases.md) | AWS credential helper for PoC; corporate IdP for MVP | Accepted phased requirement; federation configuration pending |
| [0006](0006-pre-v1-quality.md) | Purpose-led rules and documentation enforced with code | Accepted; initial guard implemented |
