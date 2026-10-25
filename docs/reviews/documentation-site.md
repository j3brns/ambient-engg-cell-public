# Documentation site verification

25 October 2026. Scope: documentation publishing and media; no application execution capability added.

The pinned Zensical build stages 71 canonical and authored publication files. `make docs-site` passes clean generation, required-page/media inventory, local hyperlinks and internal-publication exclusions. Both provider wrappers call that same target. Publishing remains gated by DOCS_PAGES_ENABLED and verified Pages configuration/access; no live Pages deployment or GitLab CI run is claimed.

The three original Symphonic clips were downloaded from its GitLab Pages distribution in MP4 and WebM. All six Git blob hashes equal the source repository snapshot 6ad8b3d7cbf330f0688a405de370c7659f4b1fe4. Asset provenance is retained alongside the files. They are editorial scenes, not screenshots of implemented Ambient workflows.

Isolated Chromium verification served the generated site over local HTTP. Actual video decoding and advancing playback passed for scenes one and two; pause and manual selection passed. Reduced-motion opened with zero video sources and the motion control disabled. Desktop widths 1440/1280 and mobile/tablet 768/390 had no horizontal page overflow or JavaScript errors. Desktop and mobile screenshots were inspected. Autoplay is attempted muted; browser policy or unavailable codecs may retain posters. These tests establish local behaviour, not universal browser support.

RC3.1a's seven chapters passed layout checks at 1280/1440/1920/768 with no page overflow or JavaScript errors. Existing component inspection, zoom, four flow scenarios, lifecycle transition/reset and contract examples passed. Kiro modes and exo-harness narrative are explanatory designs, not live Kiro evidence.

Root make check also passed: Ruff, format, size, architecture, 61 tooling tests, documentation/knowledge guards, package validation and retained UBS reporting. UBS is not a zero-findings certification; existing application dispositions remain applicable. Runtime suites were not rerun locally for this documentation change. Required remote CI must accept the final candidate before merge.

Independent review found no video/navigation blocker. GitLab Pages was moved to a later deploy stage so verification jobs must finish successfully before publication; activation on the installed instance remains unverified.
