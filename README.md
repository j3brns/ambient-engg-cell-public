# Ambient Engineering Cell

A team workspace for concurrent, queue-driven engineering with Kiro on Amazon Bedrock AgentCore.

**Status: design baseline v0.1, 24 October 2026. No deployable implementation yet.**

Move a card to Ready to request a plan, or a plan followed by implementation. Kiro can decompose authorised work into dependent child cards, execute independent assignments concurrently, repair within limits and prepare a combined change with evidence. People retain plan and change acceptance decisions.

## Design documents

- [Agreed brief and open decisions](docs/BRIEF.md)
- [Technical design and implementation backlog](docs/DESIGN.md)

## Repository and deployment context

This GitHub repository is the development home for the service. The intended delivery integration remains **on-premises GitLab**. GitHub hosting does not change that requirement.

The proposed implementation derives selected components from [AWS sample-ambient-agent](https://github.com/aws-samples/sample-ambient-agent). The upstream implementation has been inspected at commit `7b9e0f1b7d45ac4c704e6f40090d029323e43c79`. It has not been imported here.

No AWS resources have been deployed. No operational claims should be inferred from the design.

## Delivery principles

- One team workspace; concurrent assignments, including within a repository.
- Corporate, team and repository guidance resolved and pinned for each job.
- Independent checks bound to the exact revision proposed for acceptance.
- Explicit questions, approvals, attempts and recovery.
- Work continues remotely after an engineer disconnects.
- Production deployment remains outside the workspace.

The design deliberately distinguishes agreed requirements, recommendations and decisions still to validate.

## Develop and verify

Python 3.11 or later is required. From the repository root:

```bash
python -m pip install -e '.[dev]'
pre-commit install
python -m unittest discover -s tests -v
# After staging the complete change:
python scripts/check_docs.py
pre-commit run --all-files
```

The documentation hook validates staged content and relevant documentation changes. CI checks committed changes independently. Prose accuracy is a review responsibility. See [quality rules](docs/QUALITY.md), [developer setup](docs/DEVELOPMENT.md) and [agent instructions](AGENTS.md).

Current implementation: package scaffold and tested repository-quality tooling. AgentCore/Kiro execution, board and delivery adapters remain planned. The [RC3.1a HTML blueprint](docs/ambient-engineering-blueprint-rc-3-1a.html) records selected methods and the optional later KiroCrew route.
