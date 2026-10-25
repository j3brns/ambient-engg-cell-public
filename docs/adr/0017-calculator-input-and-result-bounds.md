# 0017: Bound calculator expressions and numeric results

Date: 25 October 2026 · Status: Accepted; candidate verification required

## Decision

Review of retained UBS findings exposed calculator limits that were not enforced by its earlier power fix. A short expression can return infinity or NaN, and a permitted large integer can fail during tool-response formatting. The calculator must return an explicit error rather than presenting these as successful calculations or raising from the wrapper.

Apply an explicit expression budget before evaluation: at most 4096 input characters, 512 syntax-tree nodes and depth 64. Parse once and pass the validated expression tree to SimpleEval. Retain the library's existing sequence, comprehension and safe-power checks. Reject nonfinite real and complex numeric results (both complex components must be finite) and integers above 4096 bits. The selected integer budget fits beneath Python's default decimal-conversion limit while allowing ordinary engineering calculations. Before formatting a compound response, allow at most 1024 visited values and 4096 aggregate scalar characters, counting repeated references each time they would be rendered. Enforce the integer bound within compounds and cap final response text at 4096 characters. Traverse without copying all children. Formatting errors remain tool errors. Error diagnostics are also capped at4096 characters, sanitised and avoid echoing invalid source.

## Alternatives and consequences

Relying only on SimpleEval's operand limits leaves the observed input/result failures. Renaming its eval method or replacing legitimate identifier comparisons merely to avoid scanner matches would conceal evidence without improving the owner. A general subprocess sandbox is a separate isolation design and is not introduced here.

This intentionally rejects unusually large/deep expressions and nonfinite results previously accepted. The numeric thresholds are application policy, not measured service quotas. These checks do not prove a universal CPU, allocation or process-resource boundary; tests must use small or synthetic inputs and avoid actually running dangerous expressions. The output budgets bound response formatting; they do not retrospectively bound the evaluator’s allocations. Small list/tuple/dictionary results remain supported.

Verify documented arithmetic, boundary rejection before evaluator invocation, finite result handling, wrapper failure behaviour, installed-package tests and a fresh source scan. No live model or AWS execution is required.
