# Ambient coding standards adjudication

Reviewed 24 October 2026 against upstream commit `7b9e0f1b7d45ac4c704e6f40090d029323e43c79`. Static source inspection; upstream suites were not executed for this assessment.

| Evidence | Decision and purpose |
| --- | --- |
| CDK stack 2,044 lines; signal management 988; agent core 654 | First-party module ceiling 500 physical lines; inspect cohesion at 300. Decompose resource groups, API wiring and signal policy by responsibility. Declarative code can be long, but group it by owned resources rather than waive the ceiling. |
| Jobs page 1,473 lines; signals page 956; chat panel 784 | Extract server-state hooks, forms, lifecycle actions and presentation during baseline import, retaining behaviour and tests. |
| Current knowledge compiler had Ruff complexity 30 and 63 statements despite a 207-line module | Complexity <=10, branches <=12 and statements <=50; refactor loading, validation and graph assembly. Module size cannot substitute for control-flow checks. |
| Scheduling calculation appears in scheduler and job management | Consolidate behind one tested schedule-policy owner after characterisation, not a copied helper or wrapper. |
| Most logger calls use structured extra; four use f-string messages | Preserve structured logging. Prefer f-strings for normal strings, deferred/structured arguments for logs. |
| 12 backend and 9 agent test functions found, focused on parser/session IDs and human-stop/guardrail boundaries | Preserve these tests and add missing worker claim/retry, state-write failure, scheduling, signal and frontend interaction coverage. Test function count is not case count or coverage. |
| Guardrail integration test is opt-in | Report it as skipped when unavailable; do not convert skipped live checks into deployment claims. |
| No Makefile | Add thin Make targets invoking the same checks as CI. |
| Frontend ESLint 9 with legacy config; hook/dependency versions differ | Verify and consolidate one working frontend lint/configuration model at import. This finding is a compatibility concern from source inspection, not a reproduced frontend failure. |

## Import gate

Retain the baseline ambient capabilities. Characterise behaviour, establish working test commands and decompose oversized modules before treating the imported code as the maintained runtime. Do not silently delete features to satisfy size limits. If preserving behaviour cannot be established, escalate the specific import boundary rather than waive checks or claim completion.

The selected Python checks execute now. Frontend and infrastructure-specific lint and live integration remain future gates. See [coding standards](../CODING_STANDARDS.md) and [quality rules](../QUALITY.md).
