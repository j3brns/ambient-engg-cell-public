# 0016: Publish canonical documentation through one portable site build

Date: 25 October 2026 · Status: Accepted; deployment remains conditional

## Decision

In the context of **a growing maintained application and documentation corpus**, facing **fragmented navigation and a future GitLab migration**, we decided to **use a pinned Zensical build with a generated, explicitly selected publication directory and thin GitHub/GitLab deployment adapters**, to achieve **searchable documentation without a second editorial source**, accepting **a build dependency, presentation assets and provider-specific deployment verification**.

## Alternatives and consequences

A separately authored documentation repository would drift. Publishing the complete working documentation tree could expose internal handovers and raw evidence. A bespoke application would add unnecessary runtime maintenance. The site selects canonical material; application documentation and contributor policy retain distinct navigation. RC3.1a remains an interactive HTML artefact.

The visual treatment follows the maintainer’s Symphonic site: dark hero, photographic scene carousel, readable static copy and editorial bands. Existing Symphonic scene videos and posters are reused with source provenance; the carousel plays muted clips with crossfades, not fabricated live application output. Pause, keyboard controls and reduced-motion behaviour are required.

Both providers invoke make docs-site. Pull/merge requests build and retain an artefact. Publishing requires DOCS_PAGES_ENABLED=true on the accepted default branch and verified hosting access policy. A private repository does not by itself establish site privacy. GitLab Pages configuration must be verified against the installed instance before activation.

**Verify:** locked clean build, allowlisted output, working navigation/search/assets, desktop/mobile layout, scene selection, pause and reduced-motion behaviour. GitHub execution and GitLab execution are separate evidence claims. This decision adds no application runtime dependency.
