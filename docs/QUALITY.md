# Quality rules and their purpose

Status: scaffold baseline. These rules govern work towards v1.

## Coherent changes before compatibility

A pre-v1 interface may change when that improves the owning design. Update all affected callers and tests together. Compatibility layers, monkey patches, runtime method replacement and duplicate execution paths obscure the actual contract. They are not an acceptable shortcut. A constraint that makes a proper fix impossible requires an explicit design escalation, evidence and a bounded decision before implementation.

This does not prohibit ordinary bug fixes, dependency updates or narrow adapters for external systems. An adapter has a named owner, typed contract and tests; it must not conceal failures or pretend unsupported behaviour is available.

## Documentation accuracy is an acceptance condition

The implementation, brief, architecture, operating instructions and README must describe the same system. Each behaviour change updates its owning documentation in the same commit. Proposed, implemented, locally verified and deployed states remain distinct.

The documentation guard checks the staged snapshot rather than working-tree timestamps. It requires mapped documentation changes, verifies required files and relative Markdown links, and runs again over the change range in CI. It cannot determine whether prose is true. Reviewers must verify the explanation and reject cosmetic edits made only to satisfy the guard.

## Evidence must match the claim

Use focused tests of observable behaviour and failure boundaries. Infrastructure claims require actual integration evidence; unit tests and mocks do not establish AgentCore, Kiro, GitLab or identity-provider compatibility. Commands and outcomes belong in the PR. Failed or unavailable checks remain explicit.

## Review in three rounds

1. Contract review: compare the change with the brief, supported product interfaces and authority boundaries.
2. Implementation review: inspect failure handling, concurrency, maintainability and documentation consistency; resolve findings at their owner.
3. Verification review: run the relevant checks, inspect results and assess residual limitations independently.

Agents may perform independent reviews. The implementing agent remains responsible for resolving conflicts and reporting evidence. Repeating the same test three times is not three reviews.

## Keep dependencies purposeful

The scaffold uses Python's standard library for its guard and tests. Add a dependency only when its purpose, maintenance and integration justify it. Pin build and development tools; lock application dependencies when an application is introduced. Retain the agreed baseline ambient features. Add unrelated extensions only when their purpose justifies their cost.

## Escalate concrete design conflicts

Escalate material scope changes, unverifiable security assumptions, inaccessible external systems and unavoidable workarounds. Continue independent work that does not depend on the answer. Never turn an unresolved decision into a silent default or an apparently successful stub.

## Reference and acceptance scope

These principles were compared with Modelo AGENTS.md, CONTRIBUTING.md and ADR 0004 at commit `5ed75c2e42651c70101be77ebb155518914b9610`. One writer per branch, exact-revision evidence and documentation completion transfer to this workspace. Catalogue-specific restrictions do not.

The initial CI gate executes unit tests and documentation validation, including every commit in a PR range. Python lint and formatting are now configured with pinned Ruff. Vulnerability scanning, frontend lint and deployed integration tests remain outside the implemented gate. Failed or unavailable tooling must not be labelled clean. Pre-v1 debt requires escalation and resolution, not merely an issue permitting an unbounded workaround.

## Decision records explain the trade-off

Follow [ADR 00](adr/0000-adr-convention.md): a Y-statement captures context, concern, choice, benefit and accepted downside. Keep alternatives, consequences and verification succinct; distinguish accepted design from demonstrated behaviour. Record one consequential choice per ADR.

## Knowledge curation checks

The knowledge/ bundle follows a strict project authoring profile of OKF v0.2, using JSON-object frontmatter (valid YAML), attributed source records and draft lifecycle status. The validator is not a general OKF parser. Run `python scripts/check_knowledge.py` to regenerate its deterministic graph, then `python scripts/check_knowledge.py --check` to validate the profile, attribution IDs, internal targets and graph freshness. Structural checks do not establish source truth or human review. Raw sessions and attachments stay outside the repository.

## One rule source and actionable lessons

AGENTS.md owns contributor rules; CLAUDE.md imports it without copying policies. Session lessons must change an owning rule, check or decision. ADR 0008 records the OKF/LLM Wiki choice. Review source coverage before calling material ingested, and never use structural tests as factual or deployment attestation.

## Coding checks

The [coding standards](CODING_STANDARDS.md) define naming, contract clarity, exception handling, effect boundaries and tests. Pinned Ruff enforces Python lint, formatting and imports locally and in CI. Only the configured lint families are claimed; review covers semantic standards.

## Size, complexity and test adjudication

Ruff now enforces Python complexity <=10, branches <=12, statements <=50, ordinary-string f-string preference, logging interpolation and Bugbear checks. The module-size check caps first-party Python/TS/TSX modules at 500 physical lines. Make is a thin convenience interface. Test completeness is assessed through observable boundary/failure cases; coverage targets are explicitly distinguished from implemented coverage collection. See [the ambient source review](reviews/ambient-coding-standards.md).

## GitLab verification scope

The GitLab scaffold invokes the existing quality commands and checks each committed documentation change. Local YAML parsing is syntax evidence only; target CI Lint, protected settings and live runner execution remain explicit activation checks. Do not present engineering pipeline success as a trusted production acceptance receipt.

## Dual CI maintenance

While development is hosted on GitHub, GitHub Actions and GitLab CI remain maintained adapters for the same quality checks. A changed toolchain, gate or build command must be reflected in both configurations and setup guidance in the same change. Review command parity, version pins, generated-output checks and each provider's revision range. This is a review requirement; no claim of automatic cross-provider semantic equivalence is made. GitLab runner execution remains a separate activation check.
