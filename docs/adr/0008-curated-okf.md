# 0008: Curate project knowledge in OKF; derive the graph

Date: 24 October 2026 · Status: Accepted approach; initial corpus and structural checks implemented, human content review pending

## Decision

In the context of **project intent and evidence spread across sessions, blueprints and code reviews**, facing **repeated rediscovery and obsolete suggestions becoming apparent requirements**, we decided to **maintain one source-linked OKF corpus through an LLM Wiki workflow, keep raw sessions private and derive its graph from the pages**, to achieve **portable, reviewable continuity for people and coding agents**, accepting **curation effort and explicit limits on what structural validation proves**.

## Alternatives

Transcript search alone repeatedly reconstructs context. A separate graph database duplicates state before scale requires it. An LLM-owned wiki without review can promote synthesis into authority. Embedding search may improve recall later, but cannot establish approval or provenance.

## Consequences and verification

Use OKF v0.2 with a deliberately narrow JSON-object YAML authoring profile. Generated pages remain draft until actually reviewed; do not fabricate verification metadata. Sources state access and review coverage. ADRs remain the decision authority; wiki pages explain and link them. Current context is dated and replaceable. Superseded statements remain traceable.

Graph nodes/edges are rebuildable indexes, not permissions or acceptance receipts. A code index may supplement them but must record its source revision and distinguish extracted structure from inferred relationships.

**Verify:** profile/attribution checks, internal source paths, deterministic graph regeneration, stale-graph rejection and independent provenance review. These checks do not attest factual truth, a full OKF implementation or deployed integration.

See [curation contract](../../knowledge/concepts/curation.md) and [code context options](../CODE_CONTEXT.md).
