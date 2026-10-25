# Development

## Current state and progress

This repository contains the design, curated knowledge and a quality scaffold. The baseline ambient application has not yet been imported or deployed. Use the [implementation ledger](IMPLEMENTATION_PLAN.md) for status, evidence and blockers; [CONTRIBUTING.md](../CONTRIBUTING.md) defines the review path.

## Locked setup

Use Linux or compatible WSL for the complete quality gate. The development/CI interpreter is Python 3.11.14 in .python-version; application syntax remains Python 3.11-compatible. Use uv 0.11.33, enforced by pyproject.toml, and the checked-in uv.lock. Installing the exact uv version with pip is a bootstrap step, not a hash-verified installer.

```bash
python -m pip install 'uv==0.11.33'
uv sync --locked --extra dev
uv run --locked --extra dev pre-commit install
```

The full UBS gate also requires Bash, Git, jq, ripgrep and timeout from the operating system. ast-grep 0.40.1 is locked with the development tools. CI installs jq/rg from its configured apt repositories; those OS packages and GitHub's runner image remain mutable. This is a locked Python environment, not a fully hermetic build.

## Check commands

After staging the complete change, run `make check`. It executes pinned Ruff lint/format, module-size checks, unit tests, documentation, knowledge freshness, an offline wheel/sdist build and the pinned UBS scan. Focused targets: lint, format-check, size-check, test, docs-check, knowledge-check, package and ubs-check. `make format` applies formatting. Portable logic remains in Python; Make only wires commands.

Without Make, use `uv run --locked --extra dev` before Python/Ruff commands. `uv build --offline --no-sources` is the package command; the build backend must already be available in the tool cache from locked setup. An unavailable offline build fails rather than fetching silently. CI supplies BASE/HEAD to docs-check; local runs inspect the staged index.

Pre-commit documentation and knowledge guards inspect staged blobs. An unstaged graph cannot satisfy the staged source pages. To update knowledge, run `uv run --locked --extra dev python scripts/check_knowledge.py`, review the output and stage pages with graph.json. No LLM is invoked by these checks.

## Scanner evidence

`make ubs-check` obtains only the pinned UBS source revision, verifies it and runs the selected Python scan. It does not run an installer, enable hooks or auto-update. The gate checks execution/inventory integrity, not a zero-findings score. Raw JSON, stderr and per-file digests appear under dist/quality and are retained by both CI adapters, including on failure. See [baseline disposition](reviews/ubs-baseline.md). Only Python in src/ and scripts/ is scanned currently; tests, frontend and optional analyzers are excluded and not claimed.

## Documentation ownership

Source behaviour belongs in DESIGN.md; repository checks/tests in QUALITY.md; packaging, CI and developer setup here. Update BRIEF.md when requirements change and README.md when setup/status changes. Update owning ADRs or create explicit supersession. Keep the dated [working context](../knowledge/context/current.md) current without copying the implementation ledger into a second task list.

## Layout and adoption

src/ambient_cell is the package boundary; scripts/ and tests/ contain checks; docs/ owns the design; knowledge/ contains the OKF corpus and derived graph. No application API or deployment is implemented by these directories alone. Import the pinned ambient source in its own reviewed change with history/provenance and licence notices, preserving the baseline features.

## Identity, ownership and host adapters

Keep credentials outside source/configuration and fixtures. CODEOWNERS requires separately configured branch protections and verified membership; it is not enforcement by itself. The PoC helper and live credential routes remain planned.

While GitHub is primary, maintain .github/workflows/quality.yml and .gitlab-ci.yml together. Both use the locked environment and Make gate, but their revision selection, runner and permission setup differ. See [GitLab activation](GITLAB.md). The GitLab adapter has not run on the target instance.

## Assistant context and illustrations

AGENTS.md owns shared rules; CLAUDE.md imports it with @AGENTS.md. Start with the [knowledge index](../knowledge/index.md), follow sources/ADRs and recheck the actual code revision. [Code context options](CODE_CONTEXT.md) records the Graphify evaluation gate; it is not installed.

The logo and architecture/concurrency SVGs are repository-owned, script-free design illustrations, not deployed UI captures. They were rendered with CairoSVG and visually inspected during foundation hardening. Update captions and labels with architecture changes. The interactive HTML's JSON/XML/JavaScript has static checks; full browser interaction/layout verification is still pending.

## Modelo reference

Reviewed Modelo AGENTS.md, CONTRIBUTING.md and ADR 0004 at commit 5ed75c2e42651c70101be77ebb155518914b9610. Adopted relevant ownership, exact-revision evidence, pinned UBS and documentation principles. Catalogue-specific controls were not copied. Original project-code licensing remains an owner decision.

## Pinned upstream import

The branch-scoped Ambient pinned import workflow uses an authenticated checkout to fetch the fixed public AWS source, run a history-preserving subtree import and verify all blob IDs/modes with scripts/check_ambient_import.py. It pushes only the ingestion branch without force. The retained Git bundle supports an authentic local checkout without exporting credentials. The derived upstream Python tree and contract tests now share the root Ruff gate; the imported application also runs the 500-line module check. Separate baseline reports retain the original findings. No live AWS calls are authorised for this ingestion run.

The Ambient mocked reproduction workflow runs isolated Floci 2.3.0 at the verified OCI index digest e0b292df4dc9559b7b1bf4f51bdda4bb8e269276236438cd03cae661260ea8a9. Contract tests use dummy credentials, metadata disabled and an SDK loopback egress guard. All tests are mocked/emulated; real AgentCore is scripted. Retain JUnit/emulator logs and image identity. Run contracts separately from upstream parser tests, whose stub fixtures replace boto3.

The source workflow installs config/ambient-python.lock on Python 3.11.14 and runs backend, infrastructure and agent checks in separate processes. The lock uses NumPy 2.4.2 because the original characterisation environment’s 2.5.4 requires Python 3.12. Frontend browser contracts in contracts/browser use pinned Playwright with synthetic configuration/authentication and intercepted APIs; unexpected external requests fail. See the contract README for local commands.

Frontend Vite emits version.json into dist and serves it in development without modifying tracked files. The commit comes from CI metadata or git rev-parse; source archives without Git explicitly report unknown. SOURCE_DATE_EPOCH supplies a reproducible timestamp when required. Browser contracts also verify revision metadata and clean tracked source after build.

Ambient mocked verification runs on every ingestion-branch push and pull request, including documentation-only changes, so candidate-specific acceptance does not inherit an older head’s checks through path filtering. GitLab keeps the same test commands; its target runner remains unverified.
