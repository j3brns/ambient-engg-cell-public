# Maintained ambient agent

For new repo-managed activation, use [Reviewed CodeZip runtime](#reviewed-codezip-runtime) below. The older npm CLI wrapper is retained but has not been commissioned for this environment.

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


## Reviewed CodeZip runtime

For repo-managed operational activation, `python -m agent.build_runtime --output <fresh-directory> --model-id amazon.nova-lite-v1:0 --guardrail-arn <exact-ARN> --guardrail-version <published-version>` creates a ZIP and review manifest without AWS calls, upload or invocation. It requires committed runtime source and uses `uv export --locked --extra agent` plus hash-checked binary ARM64 wheels from the root lock. The selected runtime is Python3.13 on Amazon Linux2023; the build targets manylinux2.28 because locked NumPy wheels require it. The older Python3.11 runtime appears in the API enum but its published AgentCore update-block date has passed. Root development tests remain on locked Python3.11.14.

The operational profile enables the four existing tools only: text inspection,human handover,S3 listing and S3 reading. It uses an exact published guardrail,512 output tokens,three iterations and bounded session cache. S3 reads remain limited to AGENT_S3_BUCKET_NAME; no S3 write,shell,Git or arbitrary network tool is added. The ZIP omits host-specific bin launchers and bytecode,uses deterministic metadata/files644/directories755,and includes maintained package source/configuration/licence plus locked dependencies. Its review.json binds file,ZIP,lock,requirements and source hashes. Cross-architecture packaging alone does not prove ARM execution.

After separately approved upload to a versioned S3 object, `python -m infrastructure.agent_runtime_stack --settings <reviewed-JSON> --output <fresh-assembly>` synthesizes a separate three-resource stack: runtime,execution role and a matching permissions boundary. Settings fields are account,region,runtime_name,code_bucket,code_key,code_version,model_id,model_resource_arns,guardrail_id,guardrail_version,signal_bucket. Use the exact immutable object version and selected model/profile ARN inventory. The runtime has a60-second idle timeout and300-second maximum lifetime. It uses CLI credentials rather than the application's deliberately restricted bootstrap execution role; no generic bootstrap or apply operation is performed by synthesis.

Review the actual CloudFormation template/change set before commissioning. The Create/Update caller separately needs GetObject on the source artifact; runtime-role access does not establish caller access. AgentCore creates its log group automatically,so this stack deliberately does not race it with another LogGroup resource. After the first approved invocation,discover the exact runtime-owned group and set the approved retention (14days) through an explicitly reviewed operator step. Do not claim bounded retention until that read/write/read check completes. Tracing instrumentation is disabled; no X-Ray,identity-token or resource-policy administration permission is granted.

References: [direct code deployment](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-get-started-code-deploy-python.html),[supported runtime lifecycle](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-code-deploy-supported-runtimes.html),[guardrail-enforced IAM](https://docs.aws.amazon.com/bedrock/latest/userguide/guardrails-permissions-id.html).
