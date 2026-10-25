# Maintained ambient agent

The runtime is the installed `ambient_cell.agent` package. Production code lives in
`src/ambient_cell/agent/{core,tools}` and its mocked checks in `checks/agent`.
The repository root `pyproject.toml` owns the distribution and `[agent]` extra.

```sh
uv sync --extra agent --extra dev
cp agent/config.example.yaml agent/config.yaml
AMBIENT_AGENT_CONFIG="$PWD/agent/config.yaml" uv run python -m ambient_cell.agent
uv run pytest checks/agent
```

Set `aws.bedrock.guardrail_id` and `guardrail_version` before invocation. The agent
still fails closed without them unless its explicit local-development opt-out is
set. Imports and HTTP runtime startup remain lazy: the model/tools initialize on
the first invocation.

Configuration resolution is explicit argument to `Agent(config_path=...)` or
`load_config(path)`, then `AMBIENT_AGENT_CONFIG`, then `agent/config.yaml` relative
to the process working directory. Only the default directory retains the original
`agent/config.template.yaml` fallback. Explicit missing paths fail; no packaged
example or unrelated checkout is silently loaded. The selected configuration is
loaded once and passed to tool construction, so model and tools use one snapshot.
Outside a repository/deployment working directory, set `AMBIENT_AGENT_CONFIG`.

Build the container from the repository root:

```sh
docker build -f agent/Dockerfile -t ambient-agent .
```

The Dockerfile installs the root package with `[agent]` from uv.lock using pinned Python/uv, copies the configured
`agent/config.yaml`, runs as a non-root user and starts
`opentelemetry-instrument python -m ambient_cell.agent`. Runtime dependencies,
including YAML and instrumentation, are declared only at the root.

For a local source artifact without AWS:

```sh
python agent/build_source.py --output dist/agent-source
```

The output must be new. It contains the real package under `src/`, configuration,
an `app.py` CLI entrypoint adapter and a generated packaging manifest. Its primary
runtime dependencies are derived from root `[agent]`; the generated manifest is
build output, not another maintained dependency list. Normal wheel installation
is supported; no editable install, `sys.path` change or old `core` alias is used.

`deploy_agent.sh` retains the existing AgentCore project/bootstrap, guardrail sync,
execution-role creation/pinning, role override, policy-only sync, deployment and
status flows. It prepares a fresh artifact under `dist/agent-sources/` and sets the
CLI runtime's `codeLocation` to that artifact with `app.py` as entrypoint.
`attach_agent_policies.sh` still merges and applies the scoped policy files.
Copy `.env.example` to `.env`; the backend guardrail sync reads the maintained
`infrastructure/config.yml`. The default AgentCore project is a sibling of the
repository root, never nested within its source artifact.

These scripts can perform live AWS changes when explicitly run by an operator.
No deployment was run during migration. The existing npm-distributed
`@aws/agentcore` CLI commands/configuration interface has not been live-verified;
use a reviewed deployment-tool version and validate the generated project before
an authorized deploy. Local wheel/source artifact tests and shell syntax checks
establish packaging behavior, not AgentCore deployment compatibility or model
filter effectiveness.

The example `inspect_text` tool reports counts and SHA-256 for at most65536
supplied characters. It uses only the standard library and performs no expression
execution, filesystem access or network calls. Empty input has zero lines; a
trailing newline does not add a line. The digest identifies UTF-8 bytes, not
source authenticity, trust or approval. Existing configurations must replace the
retired calculator type with `text_inspection`; no compatibility alias is kept.
