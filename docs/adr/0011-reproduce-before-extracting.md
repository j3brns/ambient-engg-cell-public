# 0011: Reproduce ambient before extracting its responsibilities

Date: 25 October 2026 · Status: Accepted direction; execution pending

## Decision

In the context of **adopting the AWS ambient baseline**, facing **behaviour loss during automated refactoring and incomplete AWS emulation**, we decided to **import a pinned baseline with history/provenance, characterise it, use pinned Floci contracts and incrementally extract testable responsibilities before adding Kiro**, to achieve **attributable changes and independently reproducible evidence**, accepting **an initial reproduction effort and separate live-AWS validation**.

## Alternatives

A rewrite loses the baseline comparison. Selective copying risks omitted capabilities. Unit mocks alone miss persistence and cross-component failures; an emulator alone cannot establish live AWS permissions, timing or runtime behaviour.

## Consequences and verification

The [ingestion plan](../AMBIENT_INGESTION_PLAN.md) defines agent packages and gates. Preserve package receipts and rerun combined-candidate acceptance at integration. Intentional bug fixes remain separate from extraction. Verify Floci operations against its pinned release; unsupported operations remain explicit gaps. Kiro is a later feature, not a substitute baseline worker during reproduction.

**Verify:** immutable source manifest/licences, existing tests, persistence/dispatch/human-continuation scenarios, pilot extraction comparison, independent clean-checkout reproduction and separately authorised AWS checks. Passing local gates does not establish deployed compatibility.
