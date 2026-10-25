# UBS baseline and disposition

Date: 24 October 2026. Scanner: UBS v5.3.13 at `0af10c926d6fbb14a1f589326d75c03f610207f0`; AST prerequisite: ast-grep 0.40.1. Pinned source was cloned and its commit and clean tree verified. No upstream installer, hooks, updates or optional uv analyzers ran.

## Executed scope

Python files under src/ and scripts/, copied into a temporary isolated scan directory. Tests, frontend, infrastructure and optional analyzers are excluded. The scanner's `uv_tools` label names potential tools; it is not evidence those optional analyzers executed. This is not an application-runtime security scan.

Command: `uv run --locked --extra dev python scripts/check_ubs.py`. The actual local run used pinned uv 0.11.33 and `--source /tmp/ambient-ubs-source` to reuse the verified source checkout. Linux/WSL requires bash, git, jq, ripgrep, timeout and the locked ast-grep CLI.

## Before and after

| Run | Files | Critical | Warning | Info | Disposition |
| --- | ---: | ---: | ---: | ---: | --- |
| Initial source snapshot | 5 | 0 | 8 | 12 | Real missing subprocess deadline found in documentation Git helper |
| After owning-helper fix and current wrapper | 5 | 0 | 5 | 12 | Scan completed; residual heuristic findings below require review |

Counts are scan observations, not a quality score. Matcher counts may also change when code is refactored. Do not attribute the entire reduction to the deadline fix alone.

## Residual findings

- **Two exact type checks:** intentionally reject bool as a JSON integer count. Python bool is an int subclass; changing these to isinstance would weaken validation. Tests exercise boolean rejection.
- **Two JSON decode warnings in the UBS wrapper:** config/report parsing propagates ValueError to the CLI boundary, which exits with failure. Catching it at that boundary is deliberate; no success-shaped fallback exists.
- **One JSON decode warning in the knowledge parser:** that function already catches JSONDecodeError and raises a contextual ValueError. The heuristic is a false positive against the existing handler.
- **Five division notices:** Path composition, not arithmetic divisors.
- **Seven concatenation notices:** short string/path/diagnostic assembly. These are informational; pinned Ruff provides the project’s selected actionable interpolation rule. No code was distorted merely to erase these notices.

No suppression baseline was introduced. This is a completed scan with findings, not clean-code evidence or a human security approval.

## Artefacts and execution gate

The latest raw JSON, stderr and source inventory/digests are written to `dist/quality/ubs.json`, `ubs.log` and `source.json`. These are generated CI artefacts, not canonical source. Latest reviewed JSON digest: `35617e997a4d4477fc8aaed9c9eb7e5d7eb986d43cbef7cb781e3ebd612b2766`. File digests bind the scan to exact working bytes; a Git commit identity is not asserted for this uncommitted local snapshot.

The gate fails on scanner crashes, missing prerequisites, empty selection, malformed or duplicate-key JSON, missing/duplicate language summaries, negative/boolean counts, mismatched inventory or inconsistent totals. A valid scanner findings exit is retained for review rather than suppressed. CI must upload artefacts even when the gate fails.
