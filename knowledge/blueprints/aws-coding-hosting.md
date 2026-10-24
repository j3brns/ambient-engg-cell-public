---
{
  "type": "Reference Blueprint",
  "title": "AWS coding-agent hosting blueprint",
  "description": "AWS coding-agent hosting blueprint reference and adaptation map.",
  "status": "draft",
  "generated": {
    "by": "codex/curator",
    "at": "2026-10-24T22:05:38+00:00"
  },
  "sources": [
    {
      "id": "article",
      "resource": "https://aws.amazon.com/blogs/machine-learning/its-safe-to-close-your-laptop-now-hosting-coding-agents-on-amazon-bedrock-agentcore/"
    },
    {
      "id": "repo",
      "resource": "https://github.com/aws-samples/sample-amazon-bedrock-agentcore-coding-agents"
    }
  ],
  "review_scope": "Article/supplied note + current README only; no code audit or deployment"
}
---

# AWS coding-agent hosting blueprint

## Reference pattern

The hosting article separates the coding harness from its execution environment: shell, checkout, dependencies, filesystem and permissions move to AgentCore. It describes workspace persistence, interactive PTY shells, command execution, shared mounts, Gateway-mediated tools and network controls.[^article]

The coding-agents repository documents labs for remote execution, parallel sessions, event-driven PR review and coordinated builders/checkers. Its parallel example combines session-local clones with Claude Code worktrees. That is not a Kiro-native worktree-management contract.[^repo]

## Adaptation and limits

Use this as the hosting and isolation reference for [our Kiro route](../architecture/engineering.md). Keep native Kiro support distinct from Claude Code flags. A separate model checker remains development evidence; protected CI and human review govern acceptance. Terminal access is lower priority; filesystem recovery is not live-process recovery.

The supplied article and current repository README describe different experiment sets. Preserve both source identities rather than assuming the current repository exactly reproduces every article command. Current README reviewed on 24 October 2026; repository not pinned, code-audited or deployed in this ingestion.

[^article]: article
[^repo]: repo
