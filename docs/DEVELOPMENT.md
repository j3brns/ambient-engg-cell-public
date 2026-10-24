# Development

## Current state

This repository contains design documents and a project-quality scaffold. It does not yet contain a deployed engineering cell. The upstream ambient application has not been imported. Application and infrastructure code will be introduced after provenance and feasibility checks.

## Layout

- src/ambient_cell/: Python package boundary for future application code.
- scripts/: repository checks, including staged documentation validation.
- tests/: isolated tests of repository checks and later application contracts.
- docs/: brief, design, quality rules and implementation evidence.
- .github/workflows/: CI verification.

## Local checks

Use Python 3.11 or later. Run the commands documented in README.md after installing the declared development tooling. Install pre-commit hooks before making commits. The documentation guard uses Git's index so unstaged prose cannot disguise an undocumented staged code change.

CI runs the same guard against the pull-request base and head revisions. Run tests before committing and include relevant outcomes in the PR. Checks do not deploy resources or access user credentials.

## Documentation ownership

Source behaviour belongs in DESIGN.md; repository tooling and tests in QUALITY.md; packaging, CI and developer setup in DEVELOPMENT.md. Update BRIEF.md when agreed requirements change and README.md when the user-facing status or setup changes. The mappings are an automated minimum, not permission to leave other affected documents stale.

## Upstream adoption

Import reviewed upstream source in its own change, preserving source attribution and licence notices. Establish reproducible local checks before adapting behaviour. The scaffold does not choose a licence for original project code on behalf of the owner.

## Identity and secrets

Keep credentials outside the repository. PoC access uses the existing AWS credential profile through the planned local helper. Never paste tokens into configuration examples or test fixtures. Live integration checks require independently provisioned access and must state their environment.

## Reference to Modelo

Reviewed [Modelo](https://gitlab.com/julianburns/modelo/-/tree/main) at commit `5ed75c2e42651c70101be77ebb155518914b9610`: AGENTS.md, CONTRIBUTING.md and ADR 0004. Adopted the principles of exact-head evidence, one writer, provider adapters, contemporaneous documentation and explicit capability limits. Catalogue-only authority rules and its particular scanner stack are not copied into this scaffold.

## README illustrations

The README uses repository-owned SVGs in docs/img/: a geometric cell logo, proposed architecture and concurrent-delivery diagrams. They contain no external resources or executable content. They describe the intended design, not a deployed system or UI capture. Update labels, captions and descriptive text in the same change when architecture changes.

## Curated knowledge

Start at [the knowledge index](../knowledge/index.md). ADRs remain the decision authority; wiki pages explain and link their context. Run `python scripts/check_knowledge.py` after curated changes and stage graph.json alongside the pages. CI and pre-commit check graph freshness without invoking an LLM. The generated graph can be deleted and rebuilt. No graph server or embedding service is required.

## Assistant entry points

Codex and other compatible tools read AGENTS.md. CLAUDE.md contains the single import `@AGENTS.md`; the target contains all shared rules. Agents start with the knowledge index and follow relevant ADR/source links, checking the actual code revision. See [code context options](CODE_CONTEXT.md) for the deliberate Graphify evaluation gate. No new indexing dependency is installed.

## Python lint and formatting

Install the development extras, then run `ruff check .` and `ruff format --check .` before tests. Ruff is pinned in pyproject.toml and used by pre-commit and CI. Use `ruff format .` to apply layout changes. The [coding standards](CODING_STANDARDS.md) distinguish automated checks from review expectations.

## Make entry point

With development extras installed and GNU Make available, run `make check` after staging changes. Use `make lint`, `make format-check`, `make size-check`, `make test`, `make docs-check` or `make knowledge-check` separately for focused feedback. `make format` applies formatting. The same underlying Python/Ruff commands run in CI; no application logic belongs in Make.

## GitLab CI

The [GitLab scaffold](GITLAB.md) supplies detached-MR/default-branch engineering checks and optional MR/issue templates. Target-instance lint and runner rehearsal are required before treating it as active. Root .gitlab-ci.yml is a setup/configuration change and requires this document to change in the same commit.

CI changes require reviewing both .github/workflows/quality.yml and .gitlab-ci.yml while GitHub is primary. Match the underlying checks and pins; retain provider-specific revision handling and document it in GITLAB.md.
