# Upstream provenance and maintained ownership

Source: [AWS sample-ambient-agent](https://github.com/aws-samples/sample-ambient-agent), pinned at 7b9e0f1b7d45ac4c704e6f40090d029323e43c79. All 134 original files, blob IDs and modes were imported with reachable history; [the immutable receipt](docs/evidence/ambient-import.json) records the original subtree. Run `python scripts/check_ambient_import.py` to verify that historical import and the retained licence. This proves provenance, not current runtime equivalence.

The maintained derivative has one implementation. The original subtree path exists in history, rather than as a second executable copy on main. Runtime ownership is now:

| Owner | Maintained location |
| --- | --- |
| Pure scheduling, matching, response and checkpoint policy | src/ambient_cell/domain |
| AWS services, Lambda handlers and job-effect composition | src/ambient_cell/platform |
| Baseline LangGraph agent and tools | src/ambient_cell/agent |
| Agent deployment assets and generated-source builder | agent |
| CDK application and infrastructure assertions | infrastructure; checks/infrastructure |
| React application | frontend |
| Unit and emulated contracts | checks/platform; checks/agent; contracts |

[MIT-0 notice](LICENSES/ambient-MIT-0.txt) and source headers are retained. The original README, contribution files, obsolete dependency manifests and documentation assets remain available at the pinned source/history; repository-owned guides supersede them. The [historical threat model](docs/reference/ambient-threat-model.md) is reference material, not current enforcement evidence. Root dependency extras and uv.lock replace duplicated Python dependency authorities; generated deployment metadata is build output.

Updates require an explicit pinned source review, a comparison with maintained owners and regression evidence. Do not automatically mirror upstream changes or restore a parallel runtime. See [ADR0015](docs/adr/0015-maintained-application.md) and the [phase R plan](docs/AMBIENT_INGESTION_PLAN.md#phase-r--maintained-application-architecture).

The maintained API uses an explicit job-enqueue-v1 admission-cache namespace rather than a Python-module-derived key. For an already running sample deployment, drain the five-minute admission cache before migration. Durable job-result keys and resource identities are retained; no automatic live migration is performed.

The imported README is retained in pinned history. Its operational instructions are reconciled into [the runbook](docs/RUNBOOK.md), with obsolete commands replaced by current owners and live checks explicitly unverified. Each tracked directory retains a current runtime, build, verification, provenance or documentation owner; no executable upstream copy remains. The site logo is generated from docs/img/logo.svg rather than maintained twice.

Rechecked AWS sample-ambient-agent main on25 October2026: its head is still7b9e0f1b7d45ac4c704e6f40090d029323e43c79, identical to our import pin. README88–89/180–184 uses plain cdk bootstrap and cdk deploy --all; maintenance uses cdk destroy --all. The source includes no custom bootstrap or environment-separated CI role commissioning policy. Its separate agent deployment helper creates the AgentCore workload role; that is not the CDK deployment/execution identity. No new source update or runtime copy is required by this check.
