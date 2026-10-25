# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
# Function to read the pinned execution role ARN out of agentcore.json.
# Creates the role (and pins it into agentcore.json) if none is set yet,
# so a genuinely from-scratch checkout deploys without requiring the
# user to hand-create or hand-paste an IAM role first. Sets the global
# EXECUTION_ROLE_ARN for attach_agent_policies/deploy_agent to use.
resolve_execution_role() {
    EXECUTION_ROLE_ARN=$(python3 -c "
import json
with open('$PROJECT_DIR/agentcore/agentcore.json', encoding='utf-8') as fh:
    doc = json.load(fh)
for rt in doc.get('runtimes', []):
    if rt.get('name') == '$AGENT_NAME':
        print(rt.get('executionRoleArn', ''))
        break
" 2>/dev/null || true)

    if [ -n "$ROLE_ARN_OVERRIDE" ]; then
        EXECUTION_ROLE_ARN="$ROLE_ARN_OVERRIDE"
        log "Using --role-arn override: $EXECUTION_ROLE_ARN"
        # Pin the override into agentcore.json, same as the created-role
        # branch below. Without this, `agentcore deploy` (which reads
        # executionRoleArn from agentcore.json, not from this script's
        # variables) would deploy the runtime under whatever role is
        # already pinned there - while attach_agent_policies scopes the
        # IAM policies onto the override role instead: the runtime ends
        # up running under a different role than the one the policies
        # were attached to.
        pin_execution_role "$EXECUTION_ROLE_ARN"
    elif [ -z "$EXECUTION_ROLE_ARN" ]; then
        log_warning "No executionRoleArn set for runtime '$AGENT_NAME' - creating one."
        EXECUTION_ROLE_ARN=$(create_execution_role)
        pin_execution_role "$EXECUTION_ROLE_ARN"
    fi

    log "Execution role: $EXECUTION_ROLE_ARN"
}

# Function to create the AgentCore Runtime execution role from
# scratch: a role trusted only by bedrock-agentcore.amazonaws.com for
# *this* account/region, with no permissions attached yet
# (attach_agent_policies fills those in from agent/policies/*.json,
# including the runtime baseline every AgentCore runtime needs to boot
# - ECR image pull, workload identity token, X-Ray/CloudWatch metrics,
# log group access). Prints the new role's ARN on stdout.
create_execution_role() {
    local role_name="AmbientAgentCoreExecutionRole-${AWS_DEFAULT_REGION}"
    local trust_policy
    trust_policy=$(mktemp)
    cat >"$trust_policy" <<EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "AllowBedrockAgentCoreAssumeRole",
      "Effect": "Allow",
      "Principal": { "Service": "bedrock-agentcore.amazonaws.com" },
      "Action": "sts:AssumeRole",
      "Condition": {
        "StringEquals": { "aws:SourceAccount": "${AWS_ACCOUNT_ID}" },
        "ArnLike": { "aws:SourceArn": "arn:aws:bedrock-agentcore:${AWS_DEFAULT_REGION}:${AWS_ACCOUNT_ID}:*" }
      }
    }
  ]
}
EOF

    local existing_arn
    existing_arn=$(aws iam get-role --role-name "$role_name" --query 'Role.Arn' --output text 2>/dev/null || true)
    if [ -n "$existing_arn" ] && [ "$existing_arn" != "None" ]; then
        log "Reusing existing role: $existing_arn" >&2
        rm -f "$trust_policy"
        echo "$existing_arn"
        return 0
    fi

    log "Creating IAM role '$role_name'..." >&2
    local role_arn
    role_arn=$(aws iam create-role \
        --role-name "$role_name" \
        --assume-role-policy-document "file://$trust_policy" \
        --description "Bedrock AgentCore Runtime execution role for the $AGENT_NAME agent" \
        --query 'Role.Arn' --output text)
    rm -f "$trust_policy"

    if [ -z "$role_arn" ]; then
        log_error "Failed to create IAM role '$role_name'" >&2
        exit 1
    fi

    log_success "Created role: $role_arn" >&2
    log "Waiting for IAM role propagation..." >&2
    sleep 10

    echo "$role_arn"
}

# Function to write executionRoleArn onto the runtime entry in
# agentcore.json so subsequent runs (and `agentcore deploy` itself)
# pick it up without re-creating a role every time.
pin_execution_role() {
    local role_arn="$1"
    # Operator-supplied values (--role-arn, --agent-name, --project-dir)
    # are passed to Python through the environment rather than being
    # interpolated into the -c source, so a value containing quotes or
    # python syntax can't change what the snippet executes.
    PIN_CONFIG_PATH="$PROJECT_DIR/agentcore/agentcore.json" \
    PIN_AGENT_NAME="$AGENT_NAME" \
    PIN_ROLE_ARN="$role_arn" \
    python3 -c "
import json
import os
path = os.environ['PIN_CONFIG_PATH']
agent_name = os.environ['PIN_AGENT_NAME']
role_arn = os.environ['PIN_ROLE_ARN']
with open(path, encoding='utf-8') as fh:
    doc = json.load(fh)
for rt in doc.get('runtimes', []):
    if rt.get('name') == agent_name:
        rt['executionRoleArn'] = role_arn
        break
else:
    raise SystemExit(f'No runtime named {agent_name!r} in {path}')
with open(path, 'w', encoding='utf-8') as fh:
    json.dump(doc, fh, indent=2)
    fh.write('\n')
"
    log_success "Pinned executionRoleArn in $PROJECT_DIR/agentcore/agentcore.json"
}
