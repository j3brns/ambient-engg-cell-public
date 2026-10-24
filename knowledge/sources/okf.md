---
{
  "type": "Reference",
  "title": "Open Knowledge Format v0.2",
  "description": "The external format specification used by this bundle.",
  "status": "draft",
  "generated": {
    "by": "codex/curator",
    "at": "2026-10-24T22:03:01+00:00"
  },
  "sources": [
    {
      "id": "spec",
      "resource": "https://github.com/GoogleCloudPlatform/open-knowledge-format/blob/main/SPEC.md"
    }
  ]
}
---

# Open Knowledge Format v0.2

OKF represents knowledge as Markdown with YAML frontmatter. Our project uses a deliberately narrow authoring profile with JSON-object frontmatter, which is valid YAML, so local tooling needs no YAML dependency.[^spec]

This profile is not a general OKF validator. Standard lifecycle values are draft, stable and deprecated. Human-review metadata must never be fabricated. See [curation contract](../concepts/curation.md).

[^spec]: spec
