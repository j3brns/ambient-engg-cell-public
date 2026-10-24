---
{
  "type": "Architecture",
  "title": "Baseline ambient application",
  "description": "Retain ambient capabilities as the enclosing system.",
  "status": "draft",
  "generated": {
    "by": "codex/curator",
    "at": "2026-10-24T22:03:01+00:00"
  },
  "sources": [
    {
      "id": "session",
      "resource": "/sources/session-2026-10-24.md"
    },
    {
      "id": "upstream",
      "resource": "https://github.com/aws-samples/sample-ambient-agent/tree/7b9e0f1b7d45ac4c704e6f40090d029323e43c79"
    }
  ]
}
---

# Baseline ambient application

Baseline preservation is the latest scope correction. The initial application includes registry, signal configuration, S3 events, scheduled work, queue-backed execution, jobs UI, standalone and job chat, stored conversations and human handovers. These are baseline capabilities, not optional leftovers from the coding route.[^session]

An observation is not authority. A sensor produces input; signal policy matches, filters and deduplicates; admission checks scope and capacity; an eligible event creates or continues durable work. Missed/uncertain outcomes need reconciliation.

The upstream sample is the implementation reference, not evidence that our cell has these features deployed.[^upstream] Execution reliability findings require confirmation against the imported revision and regression tests.

See [engineering route](engineering.md), [identity](identity.md), [history](../decisions/evolution.md) and [source article](../sources/ambient-article.md).

[^session]: session
[^upstream]: upstream

See [RC3.1 ingestion](../sources/rc31.md), [RC3.1a ingestion](../sources/rc31a.md), [contracts](contracts.md) and [lifecycle](lifecycle.md).

See the [AWS reference blueprint](../blueprints/aws-ambient.md) for supplied capabilities, adaptations and evidence limits.
