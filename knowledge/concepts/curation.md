---
{
  "type": "Playbook",
  "title": "Curated content and working context",
  "description": "One OKF corpus maintained through an LLM Wiki workflow.",
  "status": "draft",
  "generated": {
    "by": "codex/curator",
    "at": "2026-10-24T22:03:01+00:00"
  },
  "sources": [
    {
      "id": "okf",
      "resource": "/sources/okf.md"
    },
    {
      "id": "wiki",
      "resource": "/sources/llm-wiki.md"
    }
  ]
}
---

# Curated content and working context

Use OKF for the corpus format and LLM Wiki for the maintenance process.[^okf][^wiki] Keep sourced content distinct from dated working context. Raw conversations remain private; public-facing pages are sanitised proposals reviewed through Git.

Do not claim human review simply because the user approved ingestion scope. Omit verified until an actual verifier checks the specific page content. All initial pages are draft; generated metadata identifies the producer, not an authority.

Use ADRs as authoritative design records. Wiki pages link and explain them rather than creating another decision ledger. The graph is generated from concept links and source references. Typed relationships, if added, are a producer extension, not a claim about base OKF.

Ingest: identify source and access limits, extract attributed claims, compare current decisions, propose page updates, regenerate graph, run checks and review. Query: traverse index and pages, cite provenance and say when evidence is insufficient. Lint: check links, attribution, graph drift, stale context and contradictory claims; semantic checks require review.

See [history](../decisions/evolution.md), [earlier context](../sources/earlier-context.md) and [current context](../context/current.md).

[^okf]: okf
[^wiki]: wiki

Decision authority: [ADR 0008](https://github.com/j3brns/ambient-engg-cell-public/blob/foundation/scaffold-quality/docs/adr/0008-curated-okf.md). Code indexing is separate from this curated corpus; inferred code edges never authorise a design change.
