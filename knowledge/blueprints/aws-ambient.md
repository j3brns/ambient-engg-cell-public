---
{
  "type": "Reference Blueprint",
  "title": "AWS ambient agents blueprint",
  "description": "AWS ambient agents blueprint reference and adaptation map.",
  "status": "draft",
  "generated": {
    "by": "codex/curator",
    "at": "2026-10-24T22:05:38+00:00"
  },
  "sources": [
    {
      "id": "article",
      "resource": "https://aws.amazon.com/blogs/machine-learning/building-ambient-agents-with-amazon-bedrock-agentcore-from-event-driven-signals-to-human-in-the-loop-workflows/"
    },
    {
      "id": "repo",
      "resource": "https://github.com/aws-samples/sample-ambient-agent/tree/7b9e0f1b7d45ac4c704e6f40090d029323e43c79"
    }
  ],
  "review_scope": "Article + supplied note + pinned execution source; no deployment"
}
---

# AWS ambient agents blueprint

## Reference architecture

Signals create recorded jobs, optionally queued automatically. API requests enqueue work and return; a Lambda worker invokes the registered AgentCore runtime and records the outcome. DynamoDB stores agents, jobs, conversations, signals and related state. S3 uploads and scheduled occurrences are supplied triggers; webhooks and other event sources require extensions.[^article]

The application includes agent management, jobs and status views, standalone chat and job chat. Interrupted outcomes surface a human question; a reply supplies a new continuation invocation. The supplied LangGraph agent has a concrete human-input termination mechanism. This does not automatically establish equivalent behaviour in Kiro.

## Contracts and boundaries

The core outcomes are completed, interrupted and error. Correlation IDs connect job and conversation. Automatic execution is a scheduling setting, not a universal approval grant. A completed response is not independent acceptance of code. The article’s worker is bounded by its implemented Lambda invocation; that is not a universal AgentCore compute limit.

## Adaptation to our cell

Retain the baseline capabilities. Add team permissions, durable progression, attempt ownership, protected publication and the Kiro engineering route. Earlier code inspection at the pinned sample found unconditional busy updates, swallowed state failures and execution errors not propagated to the queue consumer. These are static findings, not deployed incidents.[^repo]

See [baseline scope](../architecture/baseline.md), [job contracts](../architecture/contracts.md) and [lifecycle](../architecture/lifecycle.md).

## Evidence limits

Article and supplied notes reviewed; relevant pinned execution source inspected. Not deployed or load-tested by this project. Model-specific defaults and account policies must be rechecked at implementation.

[^article]: article
[^repo]: repo
