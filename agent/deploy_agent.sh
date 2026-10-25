#!/bin/bash
# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

# Agent Core Deployment Script
#
# Deploys the agent via the `@aws/agentcore` CLI (npm package) against
# a sibling AgentCore project outside the repository root. On first run,
# this script creates that project itself (a `byo` runtime pointed at
# the generated installed-package source artifact) and creates a scoped IAM
# execution role, pinning it into the project's `agentcore.json`
# rather than letting the CLI create its own, broader default role.
# Both are reused on subsequent runs; `attach_agent_policies.sh` keeps
# the role's permissions in sync with `policies/*.json` on every run.
#
set -e  # Exit on any error

# Directory of this script (works regardless of the caller's cwd).
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
SOURCE_DIR=""

# The AgentCore CLI project lives as a sibling of this `agent/`
# directory, not inside it - creating/importing an AgentCore project
# nested inside the directory it points its `codeLocation` at triggers
# a real bug in the CLI (infinite recursive directory copy). Override
# with AGENTCORE_PROJECT_DIR if you've placed the project elsewhere.
PROJECT_DIR="${AGENTCORE_PROJECT_DIR:-$REPO_ROOT/../AmbientAgent}"
AGENT_NAME="${AGENTCORE_AGENT_NAME:-ambient}"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Logging functions
log() {
    echo -e "${BLUE}[$(date +'%Y-%m-%d %H:%M:%S')]${NC} $1"
}

log_success() {
    echo -e "${GREEN}[$(date +'%Y-%m-%d %H:%M:%S')] ✓${NC} $1"
}

log_warning() {
    echo -e "${YELLOW}[$(date +'%Y-%m-%d %H:%M:%S')] ⚠${NC} $1"
}

log_error() {
    echo -e "${RED}[$(date +'%Y-%m-%d %H:%M:%S')] ✗${NC} $1"
}

# Function to check if a command exists
command_exists() {
    command -v "$1" >/dev/null 2>&1
}

# Guard against a Python virtualenv's own `agentcore` console-script
# (from the old bedrock-agentcore-starter-toolkit package) shadowing
# the real npm-distributed `@aws/agentcore` CLI on PATH. Their CLIs
# are entirely different (this script's flags, like `--no-agent`,
# don't exist on the old one) - if a venv is active ahead of the npm
# CLI, every subsequent `agentcore` call in this script would run the
# wrong tool with confusing "no such option" errors.
check_agentcore_cli() {
    local resolved
    resolved="$(command -v agentcore)"
    case "$resolved" in
        */.venv/bin/agentcore | */venv/bin/agentcore)
            log_error "'agentcore' on PATH resolves to $resolved,"
            log_error "which is the old Python toolkit's CLI, not the npm-distributed"
            log_error "'@aws/agentcore' CLI this script requires. Deactivate the active"
            log_error "virtualenv ('deactivate') before running this script, or open a new shell."
            exit 1
            ;;
    esac
}

# Function to check prerequisites for agent deployment
check_prerequisites() {
    log "Checking prerequisites for agent deployment..."

    # Check for required commands
    local required_commands=("aws" "agentcore")
    for cmd in "${required_commands[@]}"; do
        if ! command_exists "$cmd"; then
            log_error "Required command '$cmd' not found. Please install it first."
            if [ "$cmd" = "agentcore" ]; then
                log "Install a reviewed npm-distributed @aws/agentcore CLI version; see agent/README.md"
            fi
            exit 1
        fi
    done

    check_agentcore_cli

    # Check AWS credentials
    if ! aws sts get-caller-identity >/dev/null 2>&1; then
        log_error "AWS credentials not configured or invalid. Please run 'aws configure' first."
        exit 1
    fi

    # Check for .env file
    if [ ! -f "$SCRIPT_DIR/.env" ]; then
        log_error ".env file not found in agent directory. Please create it from .env.example."
        exit 1
    fi

    log_success "Prerequisites check passed"
}

# Operational functions share the selected project/configuration with this command.
source "$SCRIPT_DIR/lib/deployment_project.sh"
source "$SCRIPT_DIR/lib/deployment_role.sh"

# Function to attach IAM policies to agent role
#
# The runtime is deployed against a pre-existing role pinned via
# `executionRoleArn` in agentcore.json (not a CLI-managed default
# role), so this step always runs to keep that role's inline policy in
# sync with agent/policies/*.json - the CLI does not manage this
# role's permissions for us.
attach_agent_policies() {
    log "========================================="
    log "ATTACHING IAM POLICIES TO AGENT ROLE"
    log "========================================="

    local ORIGINAL_DIR="$(pwd)"
    cd "$SCRIPT_DIR"

    chmod +x attach_agent_policies.sh 2>/dev/null || true

    log "Running policy attachment script..."
    if ./attach_agent_policies.sh "$EXECUTION_ROLE_ARN"; then
        log_success "Policies attached successfully"
    else
        # Hard failure on purpose: a runtime whose role is missing (or
        # carrying stale) IAM policies deploys "successfully" and then
        # fails at first use with confusing S3/Bedrock permission
        # errors. Better to stop the deploy here than report success
        # for an agent that can't do its job.
        log_error "Policy attachment failed - the deployed agent would not have"
        log_error "working S3/Bedrock permissions. Fix the error above and re-run,"
        log_error "or run: cd agent && ./attach_agent_policies.sh <role-arn-or-name>"
        cd "$ORIGINAL_DIR"
        exit 1
    fi

    cd "$ORIGINAL_DIR"
}

# Function to deploy agent core
deploy_agent() {
    log "========================================="
    log "DEPLOYING AGENT CORE"
    log "========================================="

    log "AgentCore project: $PROJECT_DIR"
    cd "$PROJECT_DIR"

    log "Validating project configuration..."
    if ! agentcore validate; then
        log_error "agentcore.json failed validation - fix it before deploying"
        exit 1
    fi

    log "Deploying via 'agentcore deploy'..."
    # -y: auto-confirm, read credentials from env (matches this
    # script's non-interactive usage everywhere else).
    agentcore deploy -y

    log "Fetching deployed resource status..."
    STATUS_JSON=$(agentcore status --runtime "$AGENT_NAME" --json 2>/dev/null || true)

    # Best-effort extraction: try a few plausible field names since the
    # CLI's `status --json` resource shape isn't guaranteed stable
    # across versions. If none match, fall back to printing the raw
    # JSON so the user can find the ARN by eye rather than the script
    # silently claiming success with no ARN.
    NEW_AGENT_ARN=""
    if [ -n "$STATUS_JSON" ]; then
        NEW_AGENT_ARN=$(echo "$STATUS_JSON" | python3 -c "
import json, sys
try:
    data = json.load(sys.stdin)
except Exception:
    sys.exit(0)
resources = data.get('resources', []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
for r in resources:
    if not isinstance(r, dict):
        continue
    name_match = r.get('name') == '$AGENT_NAME' or r.get('resourceName') == '$AGENT_NAME'
    if name_match:
        arn = r.get('arn') or r.get('runtimeArn') or r.get('agentRuntimeArn') or ''
        if arn:
            print(arn)
            break
" 2>/dev/null || true)
    fi

    if [ -n "$NEW_AGENT_ARN" ]; then
        log_success "Agent deployed successfully with ARN: $NEW_AGENT_ARN"
        export INVOKE_AGENT_ARN="$NEW_AGENT_ARN"
    else
        log_warning "Could not automatically extract the runtime ARN."
        log "Run 'agentcore status --runtime $AGENT_NAME --json' from $PROJECT_DIR and look for the runtime's ARN, or run 'agentcore fetch access --name $AGENT_NAME --type agent'."
        if [ -n "$STATUS_JSON" ]; then
            echo "$STATUS_JSON"
        fi
    fi

    cd "$SCRIPT_DIR"
    log_success "Agent Core deployment completed"
}

# Function to verify agent deployment
verify_agent_deployment() {
    log "========================================="
    log "VERIFYING AGENT DEPLOYMENT"
    log "========================================="

    if [ -z "$INVOKE_AGENT_ARN" ]; then
        log_warning "Agent ARN was not captured automatically; skipping automated verification."
        log "Run 'agentcore status --runtime $AGENT_NAME' from $PROJECT_DIR to check deployment status."
        return 0
    fi

    log_success "Agent ARN: $INVOKE_AGENT_ARN"
    log "Checking agent status via the CLI..."
    (cd "$PROJECT_DIR" && agentcore status --runtime "$AGENT_NAME") || \
        log_warning "Could not confirm status automatically (this is not necessarily an error - new deployments can take a moment to report READY)."
}

# Function to display agent deployment summary
display_summary() {
    log "========================================="
    log "AGENT DEPLOYMENT SUMMARY"
    log "========================================="

    echo ""
    log_success "Agent Core deployed successfully!"
    echo ""

    if [ -n "$INVOKE_AGENT_ARN" ]; then
        echo -e "${GREEN}Agent ARN:${NC} $INVOKE_AGENT_ARN"
    fi
    echo -e "${GREEN}Execution role:${NC} $EXECUTION_ROLE_ARN"

    echo ""
    log "Next steps:"
    echo "1. Copy the Agent Runtime ARN above to register in the platform UI"
    echo "2. Navigate to the Agents page in the web application"
    echo "3. Click 'Register New Agent' and paste the ARN"
    echo ""
    log "To invoke the agent directly:"
    echo "  (cd $PROJECT_DIR && agentcore invoke \"Hello, how are you?\")"
    echo ""
}

# Function to handle cleanup on error
cleanup_on_error() {
    log_error "Agent deployment failed. Check the logs above for details."
    log "You may need to clean up partially deployed resources manually."
    exit 1
}

# Main deployment function
main() {
    log "========================================="
    log "AGENT CORE DEPLOYMENT SCRIPT"
    log "========================================="
    log "Starting agent deployment at $(date)"

    # Set up error handling
    trap cleanup_on_error ERR

    # Run deployment steps
    check_prerequisites
    source_env
    sync_guardrail_config
    if [ "$POLICIES_ONLY" != "true" ] || [ ! -f "$PROJECT_DIR/agentcore/agentcore.json" ]; then
        build_agent_source
        bootstrap_agentcore_project
        pin_source_location
    fi
    resolve_execution_role

    if [ "$POLICIES_ONLY" = "true" ]; then
        # Re-sync the execution role's IAM policy from agent/policies/*.json
        # without a full `agentcore deploy` - for when only permissions
        # changed and the runtime itself doesn't need re-provisioning.
        attach_agent_policies
        log_success "Policy sync completed successfully at $(date)"
        return 0
    fi

    deploy_agent
    attach_agent_policies
    verify_agent_deployment
    display_summary

    log_success "Agent deployment completed successfully at $(date)"
}

# Global set by resolve_execution_role / --role-arn.
EXECUTION_ROLE_ARN=""
ROLE_ARN_OVERRIDE=""
POLICIES_ONLY="false"
SKIP_GUARDRAIL_SYNC="false"

# Parse command line arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --help|-h)
            echo "Usage: $0 [OPTIONS]"
            echo ""
            echo "Agent Core Deployment Script"
            echo "Deploys the agent via the '@aws/agentcore' CLI (agentcore deploy)"
            echo "against the AgentCore project beside the repository root."
            echo ""
            echo "Options:"
            echo "  --role-arn <ARN>    Execution role for the runtime. Takes precedence"
            echo "                      over any executionRoleArn already in agentcore.json"
            echo "                      and is pinned back into agentcore.json so the"
            echo "                      deploy and the attached IAM policies use the same role."
            echo "  --project-dir <dir> AgentCore project directory (default: sibling of repository root)."
            echo "  --agent-name <name> Runtime name within the project (default: ambient)."
            echo "  --policies-only     Re-sync the execution role's IAM policy from"
            echo "                      agent/policies/*.json without a full 'agentcore deploy'."
            echo "                      Use this after editing a policies/*.json file when the"
            echo "                      runtime itself doesn't need re-provisioning."
            echo "  --skip-guardrail-sync"
            echo "                      Don't resolve/write aws.bedrock.guardrail_id and"
            echo "                      guardrail_version into config.yaml from the backend"
            echo "                      stack's AgentGuardrailId/AgentGuardrailVersion outputs."
            echo "                      Use this if you manage those values by hand or point"
            echo "                      at a guardrail this stack didn't create."
            echo "  --help, -h          Show this help message"
            echo ""
            echo "Prerequisites:"
            echo "  - AWS CLI and the 'agentcore' npm CLI installed"
            echo "    (Install a reviewed npm-distributed @aws/agentcore CLI version; see agent/README.md)"
            echo "  - .env file present in this (agent/) directory"
            echo ""
            echo "On first run, this script creates the AgentCore project at --project-dir"
            echo "(a 'byo' runtime pointed at the generated source artifact) and an IAM execution"
            echo "role scoped to agent/policies/*.json, if they don't already exist."
            echo ""
            echo "Examples:"
            echo "  $0"
            echo "  $0 --policies-only"
            echo "  $0 --role-arn arn:aws:iam::123456789012:role/MyAgentRole"
            echo ""
            exit 0
            ;;
        --policies-only)
            POLICIES_ONLY="true"
            shift
            ;;
        --skip-guardrail-sync)
            SKIP_GUARDRAIL_SYNC="true"
            shift
            ;;
        --role-arn)
            if [ -z "${2:-}" ]; then
                log_error "--role-arn requires a value"
                exit 1
            fi
            ROLE_ARN_OVERRIDE="$2"
            shift 2
            ;;
        --role-arn=*)
            ROLE_ARN_OVERRIDE="${1#--role-arn=}"
            shift
            ;;
        --project-dir)
            if [ -z "${2:-}" ]; then
                log_error "--project-dir requires a value"
                exit 1
            fi
            PROJECT_DIR="$2"
            shift 2
            ;;
        --project-dir=*)
            PROJECT_DIR="${1#--project-dir=}"
            shift
            ;;
        --agent-name)
            if [ -z "${2:-}" ]; then
                log_error "--agent-name requires a value"
                exit 1
            fi
            AGENT_NAME="$2"
            shift 2
            ;;
        --agent-name=*)
            AGENT_NAME="${1#--agent-name=}"
            shift
            ;;
        *)
            log_error "Unknown option: $1"
            echo "Use --help for usage information"
            exit 1
            ;;
    esac
done

# Run the main function
main

# Ensure clean exit
exit 0
