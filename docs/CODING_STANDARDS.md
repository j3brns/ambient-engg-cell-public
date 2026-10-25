# Coding standards

These standards explain the code-level expectations. [AGENTS.md](../AGENTS.md) owns shared agent rules; [QUALITY.md](QUALITY.md) owns the verification process. Do not copy either into tool-specific policy files.

## Python: one consistent baseline

Use Python 3.11-compatible syntax under the maintained src/, scripts/, infrastructure/, agent/, checks/ and tests/ roots. Ruff owns formatting and import ordering: 100-character line target, py311 parser target, and E4/E7/E9/F/I/C90/PLR0912/PLR0915/UP032/G/B lint rules. Pin the tool version in pyproject.toml. The initial selection follows Modelo's lint/format approach while retaining this project's existing Python compatibility baseline.

Run `ruff check .` and `ruff format --check .`; apply formatter changes with `ruff format .`. The formatter is the authority for layout. Do not add local formatting conventions that fight it. Lint success does not imply type safety, security or correct behaviour.

## Make contracts readable

Use descriptive snake_case names for functions/variables and PascalCase for classes. Annotate public function inputs and outputs. Use precise types at external boundaries; validate untrusted runtime data rather than relying on annotations. Use small cohesive modules with one clear owner for each contract. Avoid positional tuples whose meaning is unclear and unstructured dictionaries where a stable domain contract is required.

Why: explicit names and boundaries reduce the context an engineer or agent must reconstruct before changing code. Python annotations are reviewed; no Python static type checker is claimed. Frontend TypeScript checking runs in the native build.

## Fail where recovery can be decided

Catch specific exceptions at a boundary that can retry, translate or report them. Do not swallow a failed durable write, return success after an error, or use broad exception handling to keep a workflow apparently green. Preserve the original cause when translating errors. Distinguish invalid input, transient infrastructure failure and failed acceptance.

Why: recovery needs accurate outcomes; a log entry alone does not repair state. External operations need explicit deadlines and idempotency/reconciliation where side effects can be uncertain.

## Keep logic separate from effects

Keep policy and validation testable without network access. Isolate provider-specific APIs and filesystem/process operations behind named adapters. Pass dependencies explicitly; do not alter globals, replace methods at runtime or add silent environment-dependent fallbacks. Do not add abstraction layers without a concrete boundary to serve.

Why: explicit effects make concurrency, credentials and failure handling inspectable. Pre-v1 interfaces may change coherently; compatibility scaffolding is not required to preserve accidental behaviour.

## Tests show observable consequences

Use isolated temporary directories and real Git indexes for repository tooling tests. Prefer input/outcome and failure-boundary tests over assertions that merely reproduce implementation details. Network tests are explicit integration checks, not a prerequisite for offline unit tests. Never describe mocked or local outcomes as deployed evidence.

## Frontend and infrastructure

Retain the baseline ambient application's language and framework conventions when importing it. Establish pinned native lint, formatting, build and configuration checks in that import change before modifying behaviour. Do not claim TypeScript, YAML or infrastructure lint coverage until those tools actually execute. Avoid adding a second frontend toolchain or manually copied generated outputs.

## Review and exceptions

Changes include the owning documentation, relevant tests and actual check results. Fix the owning design through v1; escalate an unavoidable workaround with concrete evidence before implementation. A suppression needs a narrow, correct rationale; never weaken a check merely to obtain a passing result.

Reference: [Modelo pyproject](https://gitlab.com/julianburns/modelo/-/blob/main/pyproject.toml), reviewed at commit `5ed75c2e42651c70101be77ebb155518914b9610`.

## Decompose by responsibility, then bound size

First-party Python, TypeScript and TSX modules under the configured code roots have a hard ceiling of 500 physical lines, including comments and blank lines. At 300 lines, review cohesion before adding more. This ceiling is a project guardrail, not a claim that 499 lines is good design. Generated output and third-party code live outside first-party code roots; do not relabel handwritten code to evade checks.

For Python, enforce cyclomatic complexity <=10, branches <=12 and statements <=50 per function with Ruff. Review functions approaching 60 logical lines. There is no separate hard function LOC cap: extracting meaningless forwarding helpers to satisfy a counter makes code worse. Split responsibilities such as source loading, validation, relationship resolution and graph assembly, not arbitrary line ranges. Keep deterministic logic separate from network/filesystem effects; avoid generic utils modules.

## Strings and logging

Prefer f-strings for ordinary interpolation; UP032 flags eligible format calls. Use structured fields or deferred parameterised logging, not f-string, percent or format interpolation in logger message arguments. Ruff G rules enforce this family. Neither f-strings nor any other formatting method escapes shell, SQL, HTML or URL arguments: use the relevant structured API or encoder. Do not log credentials or full sensitive payloads.

## Test expectations

Every new behaviour covers its success path, invalid input, relevant boundaries and recoverable/nonrecoverable failure. Durable transitions additionally cover duplicate delivery, stale attempts and uncertain effects. A bug fix includes a regression that fails before the fix. Prefer real temporary Git/filesystem interactions for repository tools; mock external service boundaries deliberately. Tests must not depend on network access unless explicitly marked as integration checks.

Keep unittest for current tooling. At baseline import, retain and run the upstream pytest suites rather than mechanically translating them. Add frontend component/interaction tests and an end-to-end signal → job → human response rehearsal. A test count is inventory, not coverage. Establish a measured branch-coverage baseline for first-party Python and target at least 85% for new runtime code, while explicitly testing every critical authority and recovery branch. Runtime coverage is now measured through separate installed-package suites; the new domain and job orchestration have an enforced 85% branch-only floor as well as the combined coverage floor. This does not establish equivalent coverage for older AWS adapters, tooling subprocesses or external services.

## One command interface

`make check` runs lint, formatter check, module size, tests, staged documentation and knowledge freshness. Individual targets allow focused feedback. Make contains only command wiring; portable logic stays in Python. Direct commands remain supported where GNU Make is unavailable. CI uses the same underlying commands; its documentation check selects a committed range instead of the local index.
