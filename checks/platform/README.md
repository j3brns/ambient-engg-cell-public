# Maintained platform checks

These checks exercise `ambient_cell.platform` adapters and the deterministic
policies in `ambient_cell.domain`. They preserve the agent/platform response,
API, queue, checkpoint, conversation and execution-ownership contracts.

Run from the repository root with the application dependencies installed:

```sh
PYTHONPATH=src python -m pytest checks/platform -q
```

An installed package also works without `PYTHONPATH`. Tests never change
`sys.path`. Boto3 factories are doubled only in test fixtures; worker tests
construct `JobWorker` with explicit `JobEffects` doubles. Domain checks need no
AWS configuration and assert that importing domain policy loads no AWS SDK.

Agent replies retain these business semantics:

| Agent status | Required content | Worker persistence |
| --- | --- | --- |
| `completed` | `result` | Conversation and completed result |
| `interrupted` | `question` | Conversation and required human action |
| `error` | `error` | Conversation and terminal error |

Transport and storage failures remain retry failures, distinct from business
errors. These mocks do not prove managed AWS delivery or external-effect safety.
Run `contracts/ambient` separately for real SDK/Powertools loopback emulator
contracts; those checks must not share the unit suite's boto3 fixture process.
