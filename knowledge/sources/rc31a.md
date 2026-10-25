---
{
  "type": "Source",
  "title": "Ambient Engineering Blueprint RC3.1a working revision",
  "description": "Ambient Engineering Blueprint RC3.1a working revision.",
  "status": "draft",
  "generated": {
    "by": "codex/curator",
    "at": "2026-10-24T22:34:02+00:00"
  },
  "sources": [
    {
      "id": "original",
      "resource": "https://github.com/j3brns/ambient-engg-cell-public/blob/b6fca1637381a47b218c83f7e4c50b7dad848bcf/docs/ambient-engineering-blueprint-rc-3-1a.html"
    }
  ],
  "source_sha256": "c5522f900a81251112e5a64709eb64c708159f17681f7c09e03503127d10cc22",
  "source_access": "project working branch; snapshot digest recorded"
}
---

# Ambient Engineering Blueprint RC3.1a working revision

The HTML was read and its conceptual architecture, implementation contracts and embedded engineering walkthrough were reviewed. This is a curated source summary, not an assertion that the depicted service is deployed.[^original]

SHA-256 of the current project working snapshot (the original link above preserves historical provenance): `c5522f900a81251112e5a64709eb64c708159f17681f7c09e03503127d10cc22`. RC3.1a is an evolving working revision; later edits require a new ingestion record/digest.

## Coverage map

| Blueprint area | Curated destination |
| --- | --- |
| Purpose, ambient signals, engineering route | [baseline](../architecture/baseline.md), [engineering](../architecture/engineering.md) |
| Architecture and component contracts | [contracts](../architecture/contracts.md) |
| Flows, waits and lifecycle | [lifecycle](../architecture/lifecycle.md) |
| Roles, configuration, identity and authority | [identity](../architecture/identity.md), [contracts](../architecture/contracts.md) |
| Operations, recovery and delivery | [lifecycle](../architecture/lifecycle.md), [evidence](../concepts/evidence-learning.md) |
| Revision decisions and later corrections | [evolution](../decisions/evolution.md), [current context](../context/current.md) |

RC3.1 used a Jira engineering example and a sequential pilot. Later conversation requires generic work intake, same-repository concurrency and retaining the full baseline ambient application. Treat those earlier example constraints as superseded, not as current requirements. RC3.1a records later choices but remains a proposal.

The diagrams and example payloads are design illustrations, not literal API compatibility evidence. Managed Harness is a separate optional execution route, not a wrapper that replaces its internal loop with Kiro.

[^original]: original

Layout revision: removed the prepended decisions panel and merged its summary, choices, communication, Crew option and gates into the original chapters. Runtime design status is unchanged.

25 October layout/editorial revision: removed temporary GitHub/bootstrap and drafting-history prose, consolidated CSS and checked six chapters at four viewport widths with Chromium. Interactive smoke checks passed; this verifies document behaviour, not deployed architecture.

25 October 2026 editorial revision: blended model-plus-harness and enterprise exo-harness rationale into the opening chapter. Added six Kiro modalities, separating local CLI/IDE/Crew, proposed interactive hosting, experimental hosted Crew and planned ambient headless execution. Current vendor documentation supports GitLab and organisation sign-in; the earlier blanket individual-preview/GitHub-only claim is not retained. This editorial synthesis does not establish hosted Kiro compatibility or a live deployment. Primary links are embedded in the HTML.
