# Agent handover

Use [AGENTS.md](../AGENTS.md) and the [implementation ledger](IMPLEMENTATION_PLAN.md#current-position). Start public repository work from GitHub `main`.

The bounded local SSO release path is merged. Its [commissioning record](https://github.com/j3brns/ambient-engg-cell-public/pull/31) reports that the approved 11-resource administrator stack reached `CREATE_COMPLETE`. The [recovery record](https://github.com/j3brns/ambient-engg-cell-public/pull/32) documents removal of a failed runtime stack. The [endpoint verification fix](https://github.com/j3brns/ambient-engg-cell-public/pull/33) records a later deployed response whose READY default endpoint omitted `targetVersion`. These are historical observations tied to their reviewed revisions. Current AWS state and full authenticated operational acceptance still need fresh evidence.

For operational resumption, establish current state with the maintained read-only procedure in the [runbook](RUNBOOK.md). Confirm the target and active source before preparing a fresh packet. Local release commands use the bounded action roles through local SSO. Change-set creation, application-boundary changes, deployment, and paid runtime acceptance each follow their documented approval gates. Use the earlier packets and CI results as historical evidence.

Public repository maintenance is current through `19ad1a4`. Frontend audit and mocked browser checks pass, the documentation is [published on GitHub Pages](https://j3brns.github.io/ambient-engg-cell-public/), and the [F07 trial](IMPLEMENTATION_PLAN.md#f07-task-tracking-trial) records the decision to defer `tk`.
