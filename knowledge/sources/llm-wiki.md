---
{
  "type": "Reference",
  "title": "LLM Wiki pattern",
  "description": "Maintenance workflow for a persistent compiled wiki.",
  "status": "draft",
  "generated": {
    "by": "codex/curator",
    "at": "2026-10-24T22:03:01+00:00"
  },
  "sources": [
    {
      "id": "pattern",
      "resource": "https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f"
    }
  ]
}
---

# LLM Wiki pattern

The pattern separates raw sources, compiled wiki and maintenance instructions, with ingest, query and lint operations. We adapt it to reviewed team knowledge: generated edits are proposals and authoritative ADRs stay in the project documentation.[^pattern]

Raw conversations are not published. Useful answers may become sourced pages through the same review path. See [curation contract](../concepts/curation.md).

[^pattern]: pattern
