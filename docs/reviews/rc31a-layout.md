# RC3.1a editorial and layout review

Date: 25 October 2026. HTML SHA-256: `b8f8eb5bbe8171fb96c5d1b7498941f0edb7cefb7063f5973df26b33f47bb7d0`.

Removed temporary GitHub/gh bootstrapping, repository-progress commentary and drafting-history prose from the reader-facing blueprint. Preserved application architecture, GitLab delivery, plan modes, concurrency and the optional Crew route. Consolidated repeated CSS overrides into the owning layout rules. Main prose uses 72ch, prose callouts 90ch at their smaller type size, and diagrams/tables retain wider canvases. Multi-column layouts stack below 1100px.

Chromium 153.0.8010.0, Playwright: all six chapters and five implementation topics checked at 1280, 1440, 1920 and 768 pixels. No page-level horizontal overflow or page JavaScript errors. At 1440px the purpose and architecture prose columns both measure 733px. Screenshots of purpose, architecture, implementation and reference were visually inspected. Independent editorial review found no visible bootstrap/session-history leakage; its heading, scenario-label and line-length findings were corrected before the final run.

Interactive smoke checks passed: 17 component selections, zoom/fit, four flow scenarios and advancement, lifecycle action/reset, contract examples, tab navigation and disclosure controls. Technical references to runtime sessions and prompts remain because they describe application behaviour.

Limits: local document checks only. No live services invoked, no deployed architecture validated, no cross-browser or print/accessibility certification. Browser packages and check scripts were temporary verification tools, not repository dependencies.

## Opening diagram wrap · 25 October 2026

The opening narrative now wraps around the existing logical-flow SVG on desktop. Below 1100px the text and diagram stack, with the diagram following the introduction. Print uses a full-width diagram. This is a layout-only correction: all reader-facing text tokens and SVG markup were compared with the main baseline and retained unchanged. Documentation and knowledge validation passed. No application code or runtime contract changed; browser rendering of this candidate remains to be verified.

## VIS01 — opening-diagram readability follow-up

25 October 2026. Base: `2a5b9c6` (contains merged-main70a21a1). Candidate HTML SHA-256: `e1e70d0525dbeea6d60bdf4daa69b9927cd8f1e78cce0394f3434c19731de25a`.

Read-only cloud-browser inspection of the published wrap at a 1363×936 CSS viewport showed the intended adjacent prose and diagram without page-level horizontal overflow. The actual diagram measured648px wide against a1120-unit viewBox. Its smallest12-unit labels therefore rendered at approximately6.94px; this is an overview, not a readable detailed view. The complete opening text remains present. These observations apply to the published base, not the changed candidate below.

The candidate adds an accessible **Expand diagram / Restore text wrap** button, preserving the wrapped overview and every original SVG element. Expanding uses the available content width. The detailed SVG has a1000px minimum width inside a keyboard-focusable, labelled scrolling region, so compact screens can scroll the diagram without widening the page. Print rules remove the control and the minimum width. Original narrative and SVG markup are retained; no application execution behaviour changes.

Verification performed: unchanged SVG markup comparison, JavaScript syntax check, documentation guard and staged knowledge validation. This is structural verification only. No rendered-candidate, compact-width interaction or print acceptance is claimed.

Browser limitation: the connected extension was unavailable in the originating context. The supported cloud fallback could inspect the live published page, but could not connect to the isolated localhost preview. Browser zoom key commands did not change the observed CSS viewport. A proposed exact-source data-document preview was explicitly rejected by the browser URL security policy, which allows only HTTP/HTTPS and prohibits indirect workarounds; no bypass was attempted. A normal authorised HTTP preview of this candidate is required before closing VIS01. Do not substitute the earlier published-page screenshot for changed-candidate evidence.


## Deployed desktop check after PR8 merge

The regular published URL was inspected in the cloud browser after merge. At1363px viewport width, the expanded SVG was1200px with no page-level horizontal overflow; detailed labels were visually readable. Expand/restore labels and aria-expanded tracked the state, and Enter restored wrapped text. This closes the earlier changed-candidate desktop expansion check. Compact/print checks remain unverified because the available browser surface has no supported viewport/print emulation.
