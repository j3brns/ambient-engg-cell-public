# Architecture decision records

Follow [ADR 00: the Y-statement convention](0000-adr-convention.md). Records are comprehensive enough to judge the trade-off and succinct enough to read during review.

These records explain the selected methods, alternatives and consequences. Accepted design does not mean deployed or verified. Changes that supersede a decision require a new ADR and updates to the owning design documentation.

| ADR | Decision | State |
| --- | --- | --- |
| [00](0000-adr-convention.md) | ADR convention, illustrated by kettle placement | Accepted convention; illustrative example |
| [0001](0001-ambient-foundation.md) | Derive from the AWS ambient sample | Selective scope superseded by ADR 0007; provenance/repair rationale retained |
| [0002](0002-durable-progression.md) | Step Functions owns durable progression | Accepted design; live integration pending |
| [0003](0003-concurrent-isolation.md) | Separate AgentCore sessions and independent clones | Accepted design; concurrency spike pending |
| [0004](0004-exact-revision-acceptance.md) | Protected GitLab checks govern change acceptance | Accepted design; adapter pending |
| [0005](0005-access-phases.md) | AWS credential helper for PoC; corporate IdP for MVP | Accepted phased requirement; federation configuration pending |
| [0006](0006-pre-v1-quality.md) | Purpose-led rules and documentation enforced with code | Accepted; initial guard implemented |
| [0007](0007-baseline-ambient.md) | Retain the baseline ambient application | Imported; derived reproduction under review |
| [0008](0008-curated-okf.md) | Curated OKF knowledge with a derived graph | Accepted approach; human content review pending |
| [0009](0009-coding-quality.md) | Complexity, module size and one quality path | Implemented scaffold and derived-source gates |
| [0010](0010-git-provider-cli.md) | gh bootstrap, glab GitLab PoC, native Git transport | Accepted direction; adapters pending |
| [0011](0011-reproduce-before-extracting.md) | Pinned reproduction, Floci contracts, incremental extraction before Kiro | G5 baseline merged; later candidate acceptance separately recorded |
| [0012](0012-authenticated-import-runner.md) | Trusted runner imports upstream history and preserves a local bundle | Executed; original source verified |
| [0013](0013-mocked-reproduction.md) | Unit mocks, offline synthesis and pinned Floci; no live AWS tests | Accepted; mocked baseline merged, no live verification |
| [0014](0014-job-result-recovery.md) | Bounded result checkpoints and conditional turn ownership | Implemented; merged mocked baseline evidence retained |
| [0015](0015-maintained-application.md) | Installed maintained package, pure domain and injected effects | Accepted; phase R verification |

| [0016](0016-documentation-publication.md) | Portable documentation publication | Implemented on GitHub Pages |
| [0017](0017-bounded-agent-mediated-surfaces.md) | Bounded agent-mediated surfaces with application-owned actions | Proposed; offline feasibility evidence |
