# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
# Build and configure source artifacts; AWS guardrail sync remains an explicit deploy step.
build_agent_source() {
    local artifact_parent
    mkdir -p "$REPO_ROOT/dist/agent-sources"
    artifact_parent=$(mktemp -d "$REPO_ROOT/dist/agent-sources/source.XXXXXX")
    SOURCE_DIR="$artifact_parent/runtime"
    python3 "$SCRIPT_DIR/build_source.py" --output "$SOURCE_DIR"
}

pin_source_location() {
    SOURCE_CONFIG="$PROJECT_DIR/agentcore/agentcore.json" \
    SOURCE_AGENT="$AGENT_NAME" SOURCE_LOCATION="$SOURCE_DIR" \
    SOURCE_PROJECT="$PROJECT_DIR" python3 -c '
import json
import os
from pathlib import Path
if Path(os.environ["SOURCE_PROJECT"]).resolve().is_relative_to(
    Path(os.environ["SOURCE_LOCATION"]).resolve()
):
    raise SystemExit("AgentCore project cannot be nested within codeLocation")
path = os.environ["SOURCE_CONFIG"]
with open(path, encoding="utf-8") as stream:
    document = json.load(stream)
for runtime in document.get("runtimes", []):
    if runtime.get("name") == os.environ["SOURCE_AGENT"]:
        runtime["codeLocation"] = os.path.relpath(
            os.environ["SOURCE_LOCATION"], os.environ["SOURCE_PROJECT"]
        )
        runtime["entrypoint"] = "app.py"
        break
else:
    raise SystemExit("No matching runtime in AgentCore project")
with open(path, "w", encoding="utf-8") as stream:
    json.dump(document, stream, indent=2)
    stream.write("\n")
'
}

# Function to create the sibling AgentCore CLI project if it doesn't
# exist yet, so a first-time run of this script needs nothing beyond
# `.env` set up. Safe to call on every run - it's a no-op once
# agentcore.json exists.
bootstrap_agentcore_project() {
    if [ -f "$PROJECT_DIR/agentcore/agentcore.json" ]; then
        return 0
    fi

    log "AgentCore project not found at $PROJECT_DIR - creating it now..."

    local parent_dir project_name rel_code_location
    parent_dir="$(dirname "$PROJECT_DIR")"
    project_name="$(basename "$PROJECT_DIR")"
    mkdir -p "$parent_dir"

    # Creating/importing an AgentCore project nested inside this
    # directory (the one its `codeLocation` points at) triggers a real
    # bug in the CLI (infinite recursive directory copy). Compare
    # resolved (`..`-free) absolute paths, not raw strings - PROJECT_DIR
    # is staged separately from the CLI project before this function runs.
    local resolved_parent_dir
    resolved_parent_dir="$(cd "$parent_dir" && pwd)"
    case "$resolved_parent_dir" in
        "$SOURCE_DIR" | "$SOURCE_DIR"/*)
            log_error "AGENTCORE_PROJECT_DIR/--project-dir ($PROJECT_DIR) resolves to"
            log_error "$resolved_parent_dir/$project_name, which is nested inside the source artifact"
            log_error "directory. That triggers a CLI bug (infinite recursive directory copy)"
            log_error "because the project's codeLocation points at its own ancestor."
            log_error "Point --project-dir at a sibling directory instead."
            exit 1
            ;;
    esac

    # Resolve the generated package artifact relative to the CLI project.
    rel_code_location=$(python3 -c "
import os, sys
print(os.path.relpath(sys.argv[1], sys.argv[2]))
" "$SOURCE_DIR" "$PROJECT_DIR" 2>/dev/null)
    if [ -z "$rel_code_location" ]; then
        log_error "Could not compute a relative path from $PROJECT_DIR to $SOURCE_DIR"
        exit 1
    fi

    if ! (
        cd "$parent_dir" \
        && agentcore create --project-name "$project_name" --no-agent --skip-git --output-dir . \
        && cd "$project_name" \
        && agentcore add agent --name "$AGENT_NAME" --type byo \
            --code-location "$rel_code_location" --entrypoint app.py --language Python \
            --framework LangChain_LangGraph --model-provider Bedrock
    ); then
        log_error "Failed to bootstrap the AgentCore project at $PROJECT_DIR"
        log "You can retry this script, or run the steps manually - see agent/README.md."
        exit 1
    fi

    log_success "Created AgentCore project at $PROJECT_DIR"
}

# Function to source environment variables
source_env() {
    log "Loading environment variables from .env..."
    if [ -f "$SCRIPT_DIR/.env" ]; then
        set -a
        source "$SCRIPT_DIR/.env"
        set +a
        log_success "Environment variables loaded"
        log "Using AWS Account ID: $AWS_ACCOUNT_ID"
        log "Using AWS Region: $AWS_DEFAULT_REGION"
    else
        log_error ".env file not found"
        exit 1
    fi
}

# Function to resolve the backend stack's AgentGuardrailId/
# AgentGuardrailVersion outputs and write them into config.yaml.
#
# Without this, an operator who forgets the manual copy-paste step
# deploys an agent that (per agent/core/agent_core.py's fail-closed
# check) refuses to start at all - better than silently running
# unguarded, but still a deploy that shouldn't need a manual step in
# the first place. This makes the common case (single backend stack,
# same account/region as the agent) fully automatic; `--skip-guardrail-sync`
# opts out for anyone managing config.yaml by hand or using a
# non-CDK-managed guardrail.
sync_guardrail_config() {
    if [ "$SKIP_GUARDRAIL_SYNC" = "true" ]; then
        log "Skipping guardrail config sync (--skip-guardrail-sync)"
        return 0
    fi

    if [ ! -f "$SCRIPT_DIR/config.yaml" ]; then
        log_warning "config.yaml not found in agent/ - skipping guardrail sync."
        log "Copy config.example.yaml to config.yaml first, then re-run."
        return 0
    fi

    local backend_config="$REPO_ROOT/infrastructure/config.yml"
    if [ ! -f "$backend_config" ]; then
        log_warning "Could not find $backend_config - skipping guardrail sync."
        log "Set aws.bedrock.guardrail_id/guardrail_version in config.yaml manually,"
        log "or pass --skip-guardrail-sync to silence this check."
        return 0
    fi

    if ! python3 -c "import yaml" >/dev/null 2>&1; then
        log_warning "PyYAML not available to python3 - skipping guardrail sync."
        log "Set aws.bedrock.guardrail_id/guardrail_version in config.yaml manually,"
        log "or run this script from an environment with PyYAML installed"
        log "(e.g. install the repository root package with its [agent] extra)."
        return 0
    fi

    local backend_stack_name multi_agent_stack_name
    backend_stack_name=$(python3 -c "
import yaml
with open('$backend_config', encoding='utf-8') as fh:
    doc = yaml.safe_load(fh)
print(doc.get('stack_name', ''))
" 2>/dev/null || true)
    if [ -z "$backend_stack_name" ]; then
        log_warning "Could not read stack_name from $backend_config - skipping guardrail sync."
        return 0
    fi
    multi_agent_stack_name="${backend_stack_name}-MultiAgent"

    log "Resolving guardrail outputs from stack '$multi_agent_stack_name'..."
    local outputs_json
    outputs_json=$(aws cloudformation describe-stacks \
        --stack-name "$multi_agent_stack_name" \
        --region "$AWS_DEFAULT_REGION" \
        --query 'Stacks[0].Outputs' \
        --output json 2>/dev/null || true)

    if [ -z "$outputs_json" ] || [ "$outputs_json" = "null" ]; then
        log_warning "Could not read outputs from stack '$multi_agent_stack_name' in"
        log_warning "region $AWS_DEFAULT_REGION. Has the backend stack been deployed there?"
        log "Set aws.bedrock.guardrail_id/guardrail_version in config.yaml manually,"
        log "or pass --skip-guardrail-sync to silence this check."
        return 0
    fi

    local guardrail_id guardrail_version
    guardrail_id=$(echo "$outputs_json" | python3 -c "
import json, sys
outputs = json.load(sys.stdin)
for o in outputs:
    if o.get('OutputKey') == 'AgentGuardrailId':
        print(o.get('OutputValue', ''))
        break
" 2>/dev/null || true)
    guardrail_version=$(echo "$outputs_json" | python3 -c "
import json, sys
outputs = json.load(sys.stdin)
for o in outputs:
    if o.get('OutputKey') == 'AgentGuardrailVersion':
        print(o.get('OutputValue', ''))
        break
" 2>/dev/null || true)

    if [ -z "$guardrail_id" ] || [ -z "$guardrail_version" ]; then
        log_warning "Stack '$multi_agent_stack_name' has no AgentGuardrailId/AgentGuardrailVersion"
        log_warning "outputs - skipping guardrail sync."
        return 0
    fi

    # Targeted regex substitution rather than a full yaml.safe_load +
    # yaml.safe_dump round-trip - config.yaml carries substantial
    # hand-written comments (guardrail rationale, tuning notes for
    # max_iterations/circuit_breaker, etc.) that a generic YAML dumper
    # would silently drop. This only rewrites the two `guardrail_*`
    # value lines, leaving every comment and the rest of the file
    # untouched. Requires config.yaml to already declare both keys
    # under aws.bedrock (as config.example.yaml does) - if it doesn't,
    # nothing is substituted and this warns instead of guessing where
    # to insert them.
    python3 -c "
import re
import sys
path = '$SCRIPT_DIR/config.yaml'
with open(path, encoding='utf-8') as fh:
    text = fh.read()
new_text, n_id = re.subn(
    r'^(\s*guardrail_id:).*$', r'\g<1> \"$guardrail_id\"', text, count=1, flags=re.MULTILINE
)
new_text, n_version = re.subn(
    r'^(\s*guardrail_version:).*$', r'\g<1> \"$guardrail_version\"', new_text, count=1, flags=re.MULTILINE
)
if n_id == 0 or n_version == 0:
    print('MISSING_KEYS', file=sys.stderr)
    sys.exit(1)
with open(path, 'w', encoding='utf-8') as fh:
    fh.write(new_text)
" || {
        log_warning "config.yaml has no existing aws.bedrock.guardrail_id/guardrail_version"
        log_warning "keys to update - skipping guardrail sync. Add them (see config.example.yaml)"
        log_warning "then re-run, or set them manually."
        return 0
    }
    log_success "Synced guardrail_id/guardrail_version into config.yaml from '$multi_agent_stack_name'"
}
