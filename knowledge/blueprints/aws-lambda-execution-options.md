---
{
  "status": "draft",
  "generated": {
    "by": "codex/curator",
    "at": "2026-10-25T00:00:00+00:00"
  },
  "type": "Reference Blueprint",
  "title": "Lambda execution options and the ambient cell",
  "description": "Verified capability boundaries and provisional relevance of Lambda forms, durability, managed capacity and tenant isolation.",
  "sources": [
    {
      "id": "pasted",
      "resource": "urn:ambient-cell:private-source:Pasted-markdown-2026-10-25"
    },
    {
      "id": "sandbox",
      "resource": "https://aws.amazon.com/blogs/compute/running-self-hosted-ai-agent-sandboxes-with-aws-lambda-microvms/"
    },
    {
      "id": "web",
      "resource": "https://aws.amazon.com/blogs/aws/announcing-aws-lambda-web-functions-for-fast-consistent-web-app-performance-anywhere/"
    },
    {
      "id": "microvm",
      "resource": "https://docs.aws.amazon.com/lambda/latest/dg/microvms-launching.html"
    },
    {
      "id": "managed",
      "resource": "https://docs.aws.amazon.com/lambda/latest/dg/lambda-managed-instances.html"
    },
    {
      "id": "timeout",
      "resource": "https://docs.aws.amazon.com/lambda/latest/dg/lambda-managed-instances-best-practices.html"
    },
    {
      "id": "durable",
      "resource": "https://docs.aws.amazon.com/lambda/latest/dg/durable-functions.html"
    },
    {
      "id": "quotas",
      "resource": "https://docs.aws.amazon.com/lambda/latest/dg/gettingstarted-limits.html"
    },
    {
      "id": "tenant",
      "resource": "https://docs.aws.amazon.com/lambda/latest/dg/tenant-isolation.html"
    },
    {
      "id": "invoke",
      "resource": "https://docs.aws.amazon.com/lambda/latest/dg/tenant-isolation-invoke.html"
    },
    {
      "id": "network",
      "resource": "https://docs.aws.amazon.com/lambda/latest/dg/microvms-networking.html"
    }
  ],
  "review_scope": "Source and selected official AWS documentation checked 25 October 2026; no SDK/API execution, benchmark or architecture adoption",
  "private_source_sha256": "a813ddc104c1498609df502ab9823c019f1dba543e314e2aad156c07593967ed"
}
---

# Lambda execution options and the ambient cell

The supplied commentary describes genuine changes, but combines distinct programming, capacity, isolation and orchestration mechanisms. Keep those dimensions separate when comparing execution routes. This is a sourced design input, not a replacement for [the current engineering route](../architecture/engineering.md) or an adopted runtime decision.[^pasted]

## Source identity and coverage

The complete supplied `Pasted markdown.md` was read; its private byte identity is retained in frontmatter. Raw prose and images are not republished. Authorship and publication date were not supplied. Its six feature areas and strategic thesis are commentary, not accepted product requirements. KQ01’s complete AWS sandbox article was also read. Its sample separates a webhook launcher, signature validation/deduplication and credential-separated per-session tool workers from the agent host; its concrete route is Claude Managed Agents, not demonstrated Kiro. Termination and deduplication do not prove full teardown or exactly-once effects. This page is the single maintained source record and synthesis for both inputs.[^pasted][^sandbox]

## Claim checks — 25 October 2026

“Confirmed” below means supported by the retrieved primary text, not exercised in this project.

| Supplied claim | Reconciled evidence | Consequence for this project |
| --- | --- | --- |
| Event, Web and MicroVM are three Lambda forms | Confirmed in the 12 October 2026 Web Functions announcement. Event Functions is the new label for the familiar event-handler form. [^web] | Do not treat ordinary queue handlers as obsolete. |
| Web Functions run a port-listening HTTP server, including multi-region deployment | Confirmed; the announcement demonstrates `aws lambda-web deploy` and optional multi-region configuration. [^web] | A possible HTTP surface; this does not migrate the current frontend/API by itself. |
| Web Functions allow up to 128 concurrent requests and active-CPU billing | Confirmed; memory is still metered while the environment exists. Lower CPU charge for I/O waits is not a free environment or a measured saving for our workload. [^web] | Evaluate concurrency safety and whole-system cost before adoption. |
| Web Functions eliminate cold starts and API Gateway cost | The source describes warm-environment sharing, not a universal latency or total-cost guarantee. | Retain authentication, routing and resilience requirements. [^web] |
| MicroVMs preserve memory/disk during suspend | Confirmed lifecycle capability. The maximum configured lifespan is eight hours **including running and suspended time**, not eight extra hours of retention. | VM continuity is bounded; durable work must survive termination elsewhere. [^microvm] |
| Durable functions support year-long workflows and no compute charge during waits | Confirmed checkpoint/replay workflow model; a one-year workflow is not a continuously running year-long invocation. This is an alternative orchestration choice, not an automatic substitute for Step Functions. [^durable] | Replay-safe side effects and authority checks still need design and tests. |
| 30,000 operations and 1 MB checkpoints | Current quotas confirm 30,000 durable operations and 1 MB per checkpoint/callback operation; cumulative persisted payload is 100 MB per execution. | A maximum payload is not permission to retain complete sensitive conversations. These are dated service constraints, not application budgets. [^quotas] |
| Managed Instances run functions on EC2 capacity in the account/VPC | Confirmed capacity-provider model, multi-concurrency and EC2 purchasing options. [^managed] | Shared mutable state and per-request filesystem use need a new review; no adoption made. |
| All Lambda variants share Firecracker isolation | Overbroad when applied to Managed Instances: their docs explicitly describe containers on EC2 Nitro, with the capacity provider as security boundary. [^managed] | Do not transfer a MicroVM threat model to a capacity-provider deployment. |
| Managed Instances provide a 90-minute timeout | Qualified: async and event-source-mapping invocations support 90 minutes, excluding MQ/DocumentDB; synchronous invocation and initialisation remain 15 minutes. [^timeout] | A long synchronous coding request cannot assume a 90-minute contract. |
| Tenant isolation prevents cross-tenant execution-environment reuse | Confirmed with configured tenant mode and the required tenant identifier. The execution role remains shared across tenants; mode is immutable at function creation and incompatible with Managed Instances. [^tenant] | Compute tenancy is not delegated resource authorisation. Bind the tenant identifier to authenticated context. |
| Tenant mode expanded across SQS, Kinesis and EventBridge | Not established by the selected tenant documentation, which demonstrates direct sync/async invoke and API Gateway mapping. Generic event-source navigation is not evidence of tenant propagation for each integration. [^invoke] | Verify each proposed trigger's supported mapping before relying on it. |
| Lambda now supersedes containers or competing platforms economically | Author interpretation. No comparative benchmark, bill model or migration assessment was supplied. | Keep as a hypothesis for evaluation, not an architectural fact. |

## KQ01 and AgentCore: complementary boundaries

The ingested AWS sandbox reference is primarily a tool-execution pattern. [AgentCore coding-agent hosting](aws-coding-hosting.md) concerns the environment around a coding harness. Hosting, tool isolation and durable job progression can be separate services; they need not be rival products.[^sandbox]

For a possible future adapter, distinguish four contracts:

1. **Dispatch:** authenticated intent, stable job/attempt identifiers, admission and retry ownership.
2. **Execution:** isolated workspace, runtime image/toolchain, bounded lifespan, result publication and termination.
3. **Authority:** initiator, executing workload and delegated permission; separately scoped launch, secret retrieval, network egress and destination mutation.
4. **Recovery:** persist accepted inputs/results outside the VM; reconcile unknown launch or action outcomes before retrying. Suspension is not a replacement for this record.

These are proposed assessment criteria inferred from the current cell boundaries. They are not implemented Lambda functionality in this repository. VPC connectivity also requires an explicit egress connector and policy; the default public egress path does not establish access to on-premises GitLab. Supported endpoint protocols include HTTP/2, gRPC and WebSockets, but protocol support does not prove a working Kiro or ACP adapter.[^network]

## Coverage and open validation

The complete pasted text was reviewed across its six feature sections, pricing/lifecycle assertions and business thesis. KQ01's complete article was read, including architecture, credential separation, lifecycle/termination, deployment prerequisites, its Claude Platform on AWS variant and security discussion. Full stack teardown is not established by worker termination; no cleanup execution is claimed. The sample repository and linked commentary were not code-audited. No commands, regional access, quotas in this account, latency, recovery, security enforcement or costs were tested live. Exact historical launch chronology outside the checked announcement metadata was not independently reconstructed.

The image-only comparison table is unavailable as structured supplied content; no inferred cells are added. Keep all pages draft. Any selection of Lambda instead of the current AgentCore/Step Functions design requires a separate evidenced decision at the appropriate implementation gate.

[^pasted]: pasted
[^sandbox]: sandbox
[^web]: web
[^microvm]: microvm
[^managed]: managed
[^timeout]: timeout
[^durable]: durable
[^quotas]: quotas
[^tenant]: tenant
[^invoke]: invoke
[^network]: network
