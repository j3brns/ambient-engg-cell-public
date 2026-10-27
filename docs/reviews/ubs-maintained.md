# Maintained Python UBS disposition

Earlier sections are historical snapshots. The latest source-bound reconciliation and finding dispositions appear in the final section; retain earlier evidence to explain changes without presenting old counts as current.

## Initial 67-file snapshot (historical)

Reviewed 25 October 2026. This review applies to the 67-file maintained Python inventory in `dist/quality/source.json`, using UBS v5.3.13 at `0af10c926d6fbb14a1f589326d75c03f610207f0` and ast-grep 0.40.1. The completed scan returned findings exit code 1: **12 critical, 21 warning, 273 info**. These raw findings remain retained; this is not a zero-finding or security approval claim.

Evidence binding:

- `ubs.json` SHA-256: `f029558f53788c9ce07896687b5d61739e8fd3ec57281cc09bc07037f3a9bdf7`.
- `source.json` SHA-256: `29e323620dd84cdd785f4b9166dc6ac374be8ee32a2343938d484e13363e3115`.
- All 67 copied review files matched the inventory's individual SHA-256 values. Paths and line numbers below refer to those exact bytes, before subsequent fixes.
- Scope: recursively selected Python under `src`, `scripts`, `infrastructure`, and `agent`; tests/checks, frontend JavaScript/TypeScript and optional analyzers are excluded. Frontend lint and tests provide separate evidence.

The review reran the pinned scanner's complete `run_constant_time_compare_checks` embedded Python detector against that exact inventory, reproducing all eleven findings, rather than extrapolating from three JSON samples. The pinned `json-loads-no-try.yml` rule was also rerun with ast-grep against the same files, reproducing all twelve AST warnings. No detector, scanner exit handling, source inventory, or source names were changed to erase findings.

## All twelve critical findings

| Maintained path and line | Compared/evaluated value | Disposition and invariant |
| --- | --- | --- |
| `src/ambient_cell/agent/tools/calculator.py:58` | `s.eval(expression)` | `s` is `simpleeval.EvalWithCompoundTypes`, not Python's builtin `eval`. The builtin-code-execution diagnosis is inapplicable. This does not establish resource safety: explicitly exposed builtin `pow` at line 43 needs a bounded exponent/resource policy; expression size and compound allocations also need owner review. Keep this concern open until that separate review/fix is verified. Do not rename `eval` merely to hide the matcher. |
| `scripts/check_ambient_import.py:60` | SHA-256 of public licence notice versus public manifest digest | Public integrity metadata, not a password, MAC authentication secret, or bearer token. Ordinary equality is appropriate. |
| `src/ambient_cell/platform/signal_api_service.py:52` | Configured bucket name versus allowed platform bucket | Public resource identifier allowlist. Rejects another bucket; no credential bytes compared. Keep allowlist rejection. |
| `src/ambient_cell/platform/signal_api_service.py:151` | `signalType` versus `s3_file_upload` | Public enum routing. No secret. |
| `src/ambient_cell/platform/signal_api_service.py:207` | `signalType` versus caller's type filter | Public enum filtering. No secret. |
| `src/ambient_cell/platform/signal_api_service.py:250` | Stored `userId` versus authenticated caller ID | Necessary ownership rejection before returning a signal. Cognito subject identifier is not the signed JWT, signature, or credential. Keep authorization equality; do not suppress the check. |
| `src/ambient_cell/platform/signal_api_service.py:293` | Requested `enabled` versus existing `enabled` | Trigger state change detection. Boolean/public state, not secret material. |
| `src/ambient_cell/platform/signal_api_service.py:316` | Stored `userId` versus authenticated caller ID | Ownership rejection before signal update. Same identifier/credential distinction; retain check. |
| `src/ambient_cell/platform/signal_api_service.py:386` | Stored `userId` versus authenticated caller ID | Ownership rejection before signal deletion. Same distinction; retain check. |
| `src/ambient_cell/platform/signal_notifications.py:34` | `signalType` versus `s3_file_upload` | Public enum selecting trigger configuration. No secret. |
| `src/ambient_cell/platform/signal_processor.py:227` | `signalType` versus `s3_file_upload` | Public enum selecting execution parameters. No secret. |
| `src/ambient_cell/platform/job_execution/api.py:137` | Job `userId` versus authenticated caller ID | Ownership rejection before status mutation/enqueue. Caller comes from API Gateway authorizer claims. It is not a comparison of raw token/signature bytes. Retain authorization check. |

The timing detector treats substrings such as `sig`, `auth`, and `digest` as sensitive and propagates that classification through expressions. This explains `signal` names and public hash matches. None of the eleven reproduced sites compares an actual authentication secret. This is a scoped finding disposition, not proof that every authentication path is secure. Authenticity of API Gateway authorizer claims remains a deployment boundary.

## All twelve JSON AST warning sites

The structural rule matches a narrow `try/except` shape and misses existing handlers, including handlers that catch `ValueError` (the superclass of `JSONDecodeError`) and larger/multiple-handler blocks. Inspecting the actual enclosing AST and function gives these boundaries:

| Maintained path and line | Actual boundary | Disposition |
| --- | --- | --- |
| `src/ambient_cell/domain/agent_response.py:35` | `decode_agent_response`, catches `(TypeError, ValueError)` at 36 | Malformed reply becomes explicit error status; no successful fallback. |
| `scripts/check_ambient_import.py:39` | CLI `main`, no JSON catch | Malformed local receipt raises and exits nonzero with traceback. Does not silently certify import. Contextual diagnostics are an improvement opportunity, not an absent failure boundary. |
| `src/ambient_cell/platform/signal_api_service.py:111` | `create_signal`, catches `JSONDecodeError` at 166 | Returns HTTP 400 for malformed client JSON. Structural false positive. |
| `src/ambient_cell/platform/signal_api_service.py:306` | `update_signal`, catches `JSONDecodeError` at 358 | Returns HTTP 400 for malformed client JSON. Structural false positive. |
| `scripts/check_knowledge.py:34` | `frontmatter`, catches `JSONDecodeError` at 35 | Raises contextual `ValueError`; CLI fails. Structural false positive. |
| `src/ambient_cell/platform/chat_management.py:64` | `handler`, catches `Exception` at 81 | Failure returns HTTP 500. Handled, but malformed client JSON should receive 400; follow-up below. |
| `src/ambient_cell/platform/agent_management.py:48` | `handler`, catches `Exception` at 72 | Same client-error classification issue. |
| `src/ambient_cell/platform/job_execution/api.py:125` | `handle_api_enqueue`, catches `Exception` at 165 | Same classification issue; parsing precedes mutations. |
| `src/ambient_cell/platform/conversation_management.py:42` | `handler`, catches `Exception` at 62 | Same client-error classification issue. |
| `src/ambient_cell/platform/conversation_management.py:141` | `get_conversation_context`, catches `Exception` at 191 | Parses internally produced history body; unexpected invalid internal JSON correctly fails as server error, without successful fabricated context. |
| `src/ambient_cell/platform/job_management.py:48` | `handler`, catches `Exception` at 72 | Same client-error classification issue. |
| `src/ambient_cell/platform/chat_execution.py:201` | `_parse_agent_response`, catches `(TypeError, ValueError)` at 202 | Malformed upstream response returns text with success flag false. No fabricated successful agent reply. |

The five malformed-client-JSON cases are a concrete response-contract improvement: add an explicit `JSONDecodeError` to HTTP 400 boundary and tests asserting no side effects before parsing succeeds. The warning does not establish an uncaught runtime exception or an authorization bypass. No code change is made by this review.

## Remaining nine warnings and informational scope

- **Two strict type checks**, `scripts/check_ubs.py:44,63`: intentional rejection of boolean JSON counts, since `bool` subclasses `int`. Replacing with `isinstance(value, int)` weakens report validation; retain checks.
- **Three textual JSON warnings**, `scripts/check_ubs.py:130,185` and `scripts/check_ambient_import.py:39`: wrapper config/report errors reach the CLI's `ValueError` failure boundary; import receipt behavior is documented above. Do not count these as three new independent vulnerabilities on top of the AST sites.
- **Two outbound-timeout warnings**, `src/ambient_cell/platform/frontend_config_handler.py:114,115`: a single real owning-client defect, `urllib3.PoolManager()` and its request lack explicit bounded connect/read deadlines in the reviewed bytes. Fix the owner with bounded timeouts and a failed-response path; parent is addressing it. This review does not claim that later fix passed or rescan counts stayed unchanged.
- **Two deprecation warnings**: `scripts/check_runtime_entrypoints.py:56` and `scripts/check_package.py:39` contain `import importlib` in subprocess program strings. The pinned regex `^import[[:space:]]+imp` lacks an identifier boundary and matches `importlib`. Neither site imports deprecated `imp` or calls `asyncio.get_event_loop()`.

The 273 informational findings are retained scanner observations, not individually certified harmless by this critical/warning review. They include syntactic/path/string notices and require ordinary review alongside Ruff, tests, dependency checks, and deployment evidence. Optional tool names appearing in UBS JSON do not prove those tools ran. A complete UBS run checks execution and inventory; it does not waive concrete defects merely because the wrapper accepts a findings exit.

## Integration requirements

Rescan the final maintained candidate after timeout/resource-boundary fixes and any other source change; retain updated JSON, logs, inventory hashes and changed finding dispositions. The review above remains historical evidence bound to its recorded digests. Do not assert these counts or line numbers describe a later candidate without rechecking it. Preserve authentication ownership checks, fail-closed parsing, exact source inventory, and strict scanner summary validation.


## Final 68-file maintained candidate review

Reviewed 25 October 2026 after the calculator, HTTP response delivery and ingress fixes. The actual completed pinned scan reports **68 files, 12 critical, 15 warning, 277 info**, with scanner findings exit code 1. The execution/completeness gate passed without changing these raw findings or suppressing rules. All 68 current source files were independently checked against their individual inventory SHA-256 values: **zero mismatches**.

Final evidence binding:

- `dist/quality/ubs.json` SHA-256: `3f991e467cf5b0a217fba6a6a408cf8d42857a1bd236fd3609b57a007e263a40`.
- `dist/quality/source.json` SHA-256: `ecc57a9309410945210659202887616fccee3d0ca3f9ee23d5a97c42dedcf6f6`.
- Scanner revision and scope roots remain those recorded above. The new maintained module `src/ambient_cell/platform/ingress.py` is included in the source inventory.

### Final critical disposition

All twelve critical findings have been independently triaged. Replaying the exact pinned timing detector against the final inventory reproduces eleven matches: all eleven locations and expressions in the historical table remain unchanged except `src/ambient_cell/platform/job_execution/api.py`, whose ownership comparison is now **line 138**. Their public-integrity, resource-identifier, enum/state and authenticated-user-identifier dispositions remain valid; no actual password, bearer-token or signature-secret equality was found among these eleven sites. The authorization checks remain present.

The twelfth finding is now `src/ambient_cell/agent/tools/calculator.py:59`, still the actual `EvalWithCompoundTypes.eval` method, not Python builtin execution. The exposed `pow` function now maps to imported `simpleeval.safe_power` at line 44, matching the exponent policy used for `**`. The previous builtin-power bypass is repaired. The method name was not obscured. Independent source tests passed normal math, policy bounds, blocked system-command/file-write expressions, and existing sequence/comprehension limits. These are bounded regression checks, not proof of a universal CPU/memory or process isolation boundary for every possible compound expression. No critical finding is left untriaged; twelve retained heuristic classifications do not mean twelve confirmed vulnerabilities or a clean security audit.

### Final fifteen warning disposition

The pinned JSON AST rule was independently replayed against the final inventory and reproduced exactly eight sites:

| Maintained path and final line | Final failure boundary / disposition |
| --- | --- |
| `src/ambient_cell/domain/agent_response.py:35` | `(TypeError, ValueError)` at 36 returns explicit error status; historical disposition unchanged. |
| `src/ambient_cell/platform/ingress.py:18` | `(ValueError, TypeError)` at 19 raises `InvalidRequestBody`; also rejects decoded non-object JSON. The five ingress owners catch that error and return HTTP 400. Structural false positive, not missing handling. |
| `scripts/check_ambient_import.py:39` | Malformed receipt still fails CLI execution nonzero with a traceback. Better contextual diagnostics remain an improvement opportunity; no silent import certification. |
| `scripts/check_knowledge.py:34` | JSON error is contextualized at 35 and fails CLI validation. |
| `src/ambient_cell/platform/chat_execution.py:201` | `(TypeError, ValueError)` at 202 returns explicit unsuccessful parse result. |
| `src/ambient_cell/platform/conversation_management.py:145` | Internal history-body decoding is guarded by `Exception` at 195 and returns HTTP 500 for unexpected internal corruption. |
| `src/ambient_cell/platform/signal_api_service.py:111` | Explicit `JSONDecodeError` at 166 returns HTTP 400; unchanged. |
| `src/ambient_cell/platform/signal_api_service.py:306` | Explicit `JSONDecodeError` at 358 returns HTTP 400; unchanged. |

The five historical client-JSON classification issues are repaired through `decode_json_object`: `agent_management`, `chat_management`, `conversation_management`, `job_management`, and `job_execution/api` catch `InvalidRequestBody` before their generic server-error handlers. Source regression tests exercise eight routes with malformed/non-object bodies and assert HTTP 400 before SDK side effects.

The remaining seven warnings are unchanged: two intentional exact-type checks rejecting boolean counts (`scripts/check_ubs.py:44,63`), three textual JSON warnings with nonzero failure boundaries (`scripts/check_ubs.py:130,185`, `scripts/check_ambient_import.py:39`), and two `import importlib` false positives from the pinned deprecation regex (`scripts/check_runtime_entrypoints.py:56`, `scripts/check_package.py:39`). No deprecation fix or scanner suppression is needed at those sites.

The two historical outbound-timeout findings are absent from the actual final report after the owning fix: `frontend_config_handler.py` configures `urllib3.Timeout(connect=3, read=7, total=10)` for its pool and request, disables retries and redirects, and raises on non-2xx responses. Independent mocked delivery tests verify these options and response rejection. This establishes the configured deadline/error contract, not real CloudFormation delivery or deployed network timing.

### Independent verification and residual limits

Independent command against maintained source: `PYTHONPATH=src .venv/bin/python -m pytest -q checks/agent/test_calculator_policy.py checks/platform/test_frontend_config_response.py checks/platform/test_ingress_body_contract.py` — **98 passed** (22 calculator, four delivery, 72 ingress cases). These use mocks where appropriate and do not establish deployed AWS behavior. The deliberately separate development `.venv` contains an older installed wheel and is not runtime acceptance evidence. A second independent command using the intended installed environment, `.venv-runtime/bin/python -m pytest -q` with the same three test paths and no `PYTHONPATH`, also passed **98 tests**. An explicit import-location check resolved the calculator under `.venv-runtime/lib/python3.11/site-packages/ambient_cell/`, establishing that this second run exercised the installed candidate. No environment was synchronized or changed by this review.

All critical and warning groups in this final report are dispositioned. The 277 informational observations remain retained and are not individually certified harmless by this review. The remaining known limits are the receipt diagnostic quality, absence of a demonstrated general calculator process resource sandbox, and the usual distinction between mocked checks/source review and deployed authentication, SDK compatibility and end-to-end behavior. None is hidden by renaming source symbols or accepting fabricated successful responses. Any later maintained-Python change invalidates this final source-hash binding and requires a fresh scan/disposition check; documentation, CI and JavaScript edits alone do not alter this Python inventory.


## Frozen phase R candidate: 70-file closure

Independent fresh reproduction at e2a8e932/tree d888f39d reproduced70 files,12 critical-labelled,17 warnings and271 informational findings; all 70 inventory hashes matched. Its raw report SHA256 is432ec475256cff4dac8ef79cc6e13cf3e6785166efdd81a673f4ded8956f06da; inventory SHA256 is08fa44f37ee85daa2a81ca7c68ddf714eb10a7f3639beb3e495e75dda13e5a20. The machine receipt retains the parent’s separately hashed raw scan as well. Snapshot paths/line offsets above remain historical.

All11 timing findings still concern public licence integrity, configured bucket/enum/state or authenticated ownership IDs; the moved API ownership comparison is now at145. The remaining critical is SimpleEval’s constrained eval method; safe_power now bounds the formerly exposed builtin power. Three strict-integer warnings intentionally reject bool as count evidence. Twelve overlapping JSON warnings have an explicit error boundary or fail the CLI nonzero; two deprecated-import warnings match importlib inside probe snippets. Added coverage and source-asset gates were inspected. No critical or warning group remains untriaged;271 informational findings remain retained, not silently declared resolved. A general process resource sandbox, live service behaviour and a security certification are not established.

Actual repairs and code/source bindings are in [the maintained review](maintained-refactor.md) and [receipt](../evidence/maintained-refactor.json). The remote Quality job reproduced the same70 / 12 / 17 / 271 totals. No scanner was weakened, renamed away or suppressed to produce these results.


## Publication candidate: historical 71-file reconciliation (UBS01)

Reviewed 25 October 2026 against merged main `70a21a1`, independently of the earlier refactor writer. The source scan and inventory were retained locally for detector replay; the scope delta and exact detector-site review are recorded below. Current CI artefacts and subsequent source-bound reviews own continued acceptance. The pinned scanner remains `0af10c926d6fbb14a1f589326d75c03f610207f0` with ast-grep 0.40.1; no rule, exit policy or suppression changed.

The completed current scan reports **71 files, 12 critical-labelled, 17 warnings and 277 informational findings**, with findings exit code 1. All **70** source hashes in the frozen phase R scanner inventory match the current files byte for byte. None was removed. The sole addition is `scripts/build_docs_site.py` at SHA-256 `e532aebd315319cf2f2faac3a5b21613f4b25ae4e87c10a89ccb9f04c52a9bb9`.

This review did not infer equivalence from equal totals. It compared every finding group's severity, title, count and description with the independently reproduced 70-file raw report (SHA-256 `432ec475256cff4dac8ef79cc6e13cf3e6785166efdd81a673f4ded8956f06da`). Exactly one group changed: informational “Division operations found - check divisors” increased from 7 to 13. Temporary scan paths and sampled ordering vary, so those were not mistaken for new findings. The pinned sensitive-comparison detector was extracted and replayed against the complete hash-verified current snapshot: all eleven sites were recovered, including API ownership at line 145. The pinned JSON AST rule was also replayed: all nine sites were recovered, including coverage receipt parsing at `scripts/check_coverage.py:43`. Both detectors were also replayed on a reconstructed hash-verified 70-file baseline: the complete normalized path/line/code lists are identical to the 71-file run (eleven comparisons and nine JSON AST sites). Existing critical/warning dispositions above therefore remain tied to unchanged source and actual detector sites, rather than a count-only assertion.

### Added publication script

The six additional division observations are the pinned AST detector matching overloaded pathlib `/` operations at lines **32, 34, 53, 71, 114 and 128**. Each combines a Path with a name/path; none performs numeric division or has a numeric zero-denominator failure. Reviewed the actual owning code: it stages an explicitly selected document set, rewrites repository-relative links, recreates the generated publication directory, checks required generated assets and reports broken local links. This review found no new critical/warning defect in that added source; that is not a proof of every possible filesystem or publication threat.

A separate one-file scan used the same pinned scanner with optional analyzers disabled and reproduced **0 critical, 0 warnings and 7 info**. Six are those pathlib sites. The extra one-file observation is the scanner's project-wide definition-versus-return count heuristic; intended `None` methods/staging/check routines need no explicit return. It does not add one to the full-project delta because that heuristic is computed over the whole input, not per-file additive totals. Its raw result remains in the original UBS01 worktree/history; no additional active receipt file is required.

**Disposition:** the expanded-scope audit finding is closed for those input hashes. All twelve critical-labelled and seventeen warning observations remain explicitly retained under the existing dispositions; none was suppressed or relabelled in the scanner. The 277 informational observations are retained, not certified harmless as a class. This closes the scanner reconciliation only; it does not sign off repository documentation freshness, visual acceptance, live service behaviour or general security. A later Python change needs fresh scanning and reassessment.


## Concrete calculator and receipt remediation

CAL01 source-focused tests reproduce the earlier failures before their fixes: nonfinite real/complex results, oversized integers, expression complexity, output amplification and oversized diagnostics. The final source-focused suite has60 passing tests and100% calculator statement/branch coverage; these are provisional until the integrated installed package is tested. ADR0017 and DESIGN own the application budgets, QUALITY owns verification. CLI01 adds contextual receipt validation with seven real CLI/filesystem regressions. No eval method, legitimate identifier comparison or scanner rule was renamed or suppressed. Fresh integrated scan/disposition follows changed source bytes.


## Current owner remediation: 71 files, 16 warnings (UBS02)

Reviewed fixed source candidate `410096cce1a727cc2d2bbadfe88897a35d76f095` on 25 October 2026. The fresh pinned scan completed with **71 files, 12 critical-labelled findings, 16 warnings and 278 informational observations**, findings exit code 1. The scanner revision remains `0af10c926d6fbb14a1f589326d75c03f610207f0`, Python module SHA-256 `71f8293da322c5718a317f9c441fac94906d0714d823c7be3e414ef8754c3d7b`, ast-grep 0.40.1 and optional analysers disabled. No rule, exit policy or suppression changed.

Against UBS01, 68 scanned source files are byte-identical; exactly three changed, with no additions or removals:

| Changed owner | Current SHA-256 |
| --- | --- |
| `scripts/check_ambient_import.py` | `c1f685b4fb6854dca013039263392559f5836852c8d1b21dc57be00f679f0b6e` |
| `src/ambient_cell/agent/tools/calculator.py` | `aeaf5a6bf47be0026fbb1df11acfb5cf170d8579e51c3c9b957e149232567c85` |
| `scripts/build_docs_site.py` | `20bc81e2491b8ed2125ad09cd0e2b72dbe4373d2d426b4f460b5f76b9a5b3645` |

Each current source byte was checked against the complete scan inventory. Every finding group's severity/title/count/description was compared with UBS01, rather than inferring equivalence from totals. Two groups changed: textual **JSON-without-handling fell from three to two**, and informational **string concatenation increased from 21 to 22**. Other groups are unchanged; sampled ordering and temporary paths are not new findings.

### Repairs and retained labels

- **Calculator method call, line 141:** still the explicit `EvalWithCompoundTypes.eval` method, not Python builtin execution. Input length 4096, AST nodes 512 and depth 64 are checked before evaluator construction, and the validated tree is reused. Existing safe-power and sequence/comprehension policies remain. Numeric results reject nonfinite float or complex components and integers above 4096 bits. Compound formatting checks repeated rendered values and aggregate characters, and final success/error text is capped at 4096 characters. Diagnostics are printable, bounded and do not echo invalid source. These repair the demonstrated finite-result, formatting, complexity and diagnostic failures; the critical heuristic label is retained. The added informational concatenation is line 90's bounded truncation plus literal ellipsis, not untrusted code execution or an accidental numeric/string mix. ADR0017 and DESIGN own the selected limits.
- **Import receipt, line44:** explicit `JSONDecodeError` yields filename/line/column context. File/encoding errors, non-object JSON, invalid full SHAs and unavailable commit objects also fail contextually before source inventory. Missing receipts are permitted only during explicit generation. Licence verification precedes success output and receipt writing. The textual warning disappeared because handling was repaired; the AST heuristic still flags this visibly handled call.
- **Publication staging:** the changed source explicitly includes canonical RUNBOOK and maps the existing logo source into its generated asset path. There is no second editorial source. Replaying the pinned division AST pattern finds the same six pathlib operations, now at 33, 35, 55, 73, 116 and 130; none has a numeric denominator.

The exact pinned sensitive-comparison detector was replayed on a complete hash-verified current snapshot. All **eleven file/code sites** equal UBS01; only the public licence-integrity comparison moved from line 60 to 84. No secret comparison or renaming was introduced. The exact pinned JSON AST rule was replayed over the same snapshot: **nine sites** remain. Import receipt parsing changed from `check_ambient_import.py:39` to `:44`, now caught; the other eight path/line/code sites match their prior reviewed boundaries. Current warning accounting is **three intentional strict-int checks, two scanner-CLI textual JSON checks with nonzero failure, nine guarded/contextually failing JSON AST observations and two importlib deprecation-regex false positives = sixteen**. All twelve critical-labelled and sixteen warning observations are dispositioned; no labels were suppressed.

### Independent evidence and limits

A fresh independent run first verified the parent's non-editable installed calculator bytes equal the scanned source hash above, then passed **60 calculator tests**. A separate run passed **seven CLI/filesystem tests**, including actual 134-file historical import and retained-licence verification. Tests exercise complex/real finiteness, errors and successful output budgets, rejection before evaluator construction and ordinary/compound arithmetic. They use small or synthetic boundary cases, not dangerous allocation attempts. Parent full runtime/coverage, packaging and site checks are separate integration evidence.

Exact local evidence SHA-256 bindings:

| Evidence | SHA-256 |
| --- | --- |
| `dist/quality/ubs.json` | `5e1f47636469496f47b4fa651a961ab1f5e964a2746d50091b1e98f7921cf3b2` |
| `dist/quality/source.json` | `c61ae04bbc579136f1fbd619f506109a709efa3c2a34f6582546c20aeb5c8a3f` |
| Independent calculator log | `4ec47ac4ace25090235b15d09739fbbf184204c0c09ecb2075d36b83a2bf5441` |
| Independent import-diagnostic log | `7cf73830ce33168be57cf72ca933ae85cfef43346bcb33f72a3d416d87724f08` |

Raw scanner/inventory evidence remains under the coordinator's `dist/quality/`; independent logs remain `/tmp/ubs02-final-calculator-tests.log` and `/tmp/ubs02-final-import-tests.log`. They are local evidence, not invented durable CI artefacts. Final Quality CI must retain its own scanner artefacts under the existing workflow before remote acceptance. No new repository receipt/report file was created for this review.

**Disposition:** the concrete owning fixes and the current scan are reviewed for the exact source hashes above. This closes UBS02 at source-review/boundary-test level, subject to final integrated CI and human acceptance. It is not a zero-vulnerability assertion. Parsing/evaluation remains in-process; result checks cannot retrospectively bound evaluator allocations, and no universal CPU/memory sandbox is established. All 278 informational observations and Python-scope exclusions remain explicit. Live AWS, Kiro and target GitLab remain unverified. Later Python changes require renewed scanning and disposition binding.


## Owner-selected example replacement

The owner subsequently retired the calculator instead of adding process isolation. Source15973ec replaces it with a bounded, standard-library text metadata tool and removes SimpleEval, the calculator module/tests and its unmerged standalone policy ADR. The installed cold-import probe was migrated as an affected caller. Earlier calculator hardening results remain historical.

The fresh full scan contains71 Python files:11 critical-labelled public-identifier/integrity comparisons,16 warnings and277 informational observations. The evaluator critical site is absent because the executable tool was actually removed, not renamed or suppressed. The remaining critical and warning owners retain the previously reviewed failure boundaries; the cold-import probe's importlib regex false positive remains the same import statement. Current tool/factory/exports contain no expression evaluator or new secret comparison. Existing strict-count and handled-JSON dispositions remain applicable.

Current raw scan/inventory SHA-256: `972725457a034df1ad38556c02c827041914aec52556ca48470f837ad0284c51` / `7cee11269b37de60b701dba5ed43a6d7f5932ae4619ccc52e83af362d5402efb`. Candidate CI must retain its own raw artefacts; these local bindings do not invent remote acceptance. Independent replacement review passed17 focused inspection/configuration tests. Fresh installed suites passed194 platform,13 infrastructure and46 agent tests; the migrated SDK-denied cold-import probe passed separately after exposing its stale calculator import. No general security or visual certification is asserted.


## Runtime recovery/logging/retention follow-up —25 October2026

Fresh pinned scan:72 Python files,10 critical-labelled comparisons,14 warnings and289 informational observations. All selected source hashes match this candidate; scanner revision/rules/optional-analyser policy are unchanged. Raw local report SHA-256 `ef0db29bfb365e538decd8add6ea202c935e2bde9a0b1521f3dd01292a684aa7`; inventory `b7c6c55f89e7d778fa5526b25221848c72bd58a977af486d938a22f9885cab18`. Remote Quality must retain its own source-bound artifacts; this local record is not independent security certification.

The scanner's actual comparison detector was replayed against the complete selected inventory and produced10 sites: licence digest equality; the allowed signal bucket; signalType selection in provisioning/listing/notification/processing; three signal ownership comparisons; and job API ownership. These compare public configuration, integrity digests or authenticated principal identifiers, never secret token/signature bytes. The new provisioning comparison is classified because the detector propagates the substring "sig" from signal identifiers. Retain these authorization/state checks. No detector or symbol was renamed to evade a finding.

All14 warning labels were reviewed by owner:

| Group | Count | Boundary/disposition |
| --- | --- | --- |
| Exact integer type checks |3 | check_ubs count validation and check_coverage counters intentionally reject booleans, which Python treats as integers. Signal/config boolean validation uses isinstance(bool), which remains strict because bool cannot be subclassed. |
| Textual json.loads outside local try |2 | check_ubs loads its checked-in config and scanner report inside scan; main catches ValueError and fails the gate. No malformed report is accepted. |
| AST JSON rule |7 | agent_response, ingress, check_ambient_import, check_knowledge, check_coverage, conversation_management and chat_execution all have enclosing parse/error boundaries. The pattern fails to recognise these catch shapes; malformed request/receipt/coverage and response regressions remain required. |
| Deprecated API regex |2 | Embedded installed-probe source imports importlib in check_package/check_runtime_entrypoints; the unbounded regex prefix matches "import imp" inside "import importlib". No deprecated imp module is imported. |

Payload and exception-text logging were repaired at their owning sites; the new log-derived alarms catch handled operational errors. Input flags, notification failure, queue replay uncertainty, item growth and retention are verified by behavioural and synthesis checks separately from scanner totals. The extra module is the shared bounded-conversation owner. No suppression or zero-vulnerability assertion is added. Standalone-chat replay, long-session storage migration and live IAM/recovery still require separate work.

## Delivery preparation follow-up —25 October2026

Fresh pinned scan covers74 Python files:11 critical-labelled comparisons,25 warnings and332 informational observations. Raw report SHA2568a9fdd9fcae94426179a49e1f01dcf5bdf16dda1429ec753b4d0961ce07df161; source inventory5f2bcc89f1670f5e6ff69f9335cc29345b63df152e0758f156432022b5580ea9. Optional analysers and scanner rules remain unchanged. Remote CI must retain its own exact-source artifacts.

The additional critical label is sandbox_delivery's comparison of an assembly SHA256 against its public approval digest. The pinned comparison detector reproduced that exact site; it compares integrity metadata, not secret authentication material. Existing ten dispositions remain applicable. No comparison or scanner rule was altered to evade the detector.

Warning groups are now3 intentional exact-int checks,7 textual JSON parse warnings,12 AST JSON parse warnings,1 aggregate open/with warning and2 deprecated-prefix false positives. The five new JSON sites are the authenticated response decoder in check_deployment and four assembly/manifest decoders in sandbox_delivery: their CLI reporting boundaries fail closed on malformed input. The smoke malformed-JSON regression and assembly validation tests cover those outcomes. The open/with detector counts textual occurrences rather than resource lifetime; check_deployment obtains a response then enters with response, including HTTPError responses, so the handle is closed. These are reviewed scanner dispositions, not a claim of vulnerability-free code or live acceptance.

## Preparation warning remediation —25 October2026

Fresh pinned scan:74 files,11 critical-labelled public comparisons,27 warnings and332 informational observations. Raw report405fe212688422721512151c702349944031c570ed5d9ea65b392232bf481c64; inventoryaa8eb0bd3efe55d49c61588523fa48dae13d58f3384a98829d1e11a9540f58ec. The two added warning labels are the textual/AST matches for the delegated-role manifest decoder in sandbox_delivery. The enclosing CLI reporting boundary fails closed; the mismatch regression verifies refusal before AWS work. Prior comparison, exact-int, open/with and deprecated-prefix dispositions still apply. No scanner policy/suppression changed. Fresh remote CI evidence remains required.

## Offline bootstrap review tooling —25 October2026

Pinned scan75 files:12 critical-labelled comparisons,33 warnings,335 info. Raw report33ed8690c67c33b042b4b7f7d412d0ae8b1f964f2154f130067360cca1b7f520; inventoryff7e52cf958d7ec6ea47fbd134ccc57c3515745c29412de03ad006f31216f67d. The extra critical site compares the public pinned standard-template fingerprint, not secret material. Three new JSON decoder sites each receive textual and AST warning labels; invalid source data raises before the success message and never calls AWS. The CLI is an offline review generator, not an apply command. Earlier dispositions remain; no scanner/symbol/suppression changes were made to evade findings.

## Scoped bootstrap policies and boundary —25 October2026

Fresh pinned scan covers76 files:12 critical-labelled comparisons,35 warnings and351 informational observations. Raw report SHA256 `cb9abc1d3be2d5b0ba77aa69993069b599b34493d4ff24b900a4e8242c215943`; source inventory `1a00f52108a4bf43531b779f9796132820811493650ba8baadeaf7a03126701b`. All76 selected source hashes match this candidate. The12 public configuration/ownership/integrity comparisons retain the preceding dispositions. Warning groups are3 intentional exact-int checks,12 textual JSON parses,17 AST JSON parses,1 aggregate open/with false positive and2 deprecated-prefix false positives. The added assembly-review decoder rejects malformed or mismatched seals before packet generation; regression tests exercise these failures. Existing enclosing CLI parse boundaries remain fail closed. No scanner rules, symbols or suppressions changed. These dispositions do not establish live IAM acceptance or vulnerability-free code; remote CI must retain its own source-bound artifacts.


## Linux failure-reporting candidate —25 October2026

Candidate `5d81a17c5e06873aabba141da76d2e3073ac894d`: pinned scan covers77 files,12 critical-labelled comparisons,36 warnings and358 informational observations. Raw report SHA256 `d0a89311fe42799da89bf36db2958c4ca6e58c70217f759d93915ca594acdea2`; inventory `f044594707c4a56bde3e428fe0d1b7cd9896f5295f947e1d2e07ce89ac8b0253`. All77 inventory hashes match local source. Comparing every selected file with reviewed source1329473 identifies only the changed sandbox_delivery owner and new sandbox_reporting owner;75 selected files are byte-identical.

The changed delivery owner retains the same public assembly-digest comparison and JSON decode boundaries. Its CLI fails closed and now retains sanitized operation context. The new warning is the reporting owner's JSON decoder at line201: it is inside a try catching ValueError/OSError; malformed/non-object receipts become incomplete, covered by regression tests. Remaining warning groups are3 intentional strict-integer checks,12 textual JSON warnings,18 AST JSON warnings including this new site,1 aggregate open/with heuristic and2 importlib-prefix false positives. Existing dispositions remain applicable to unchanged sites. The new report owner has no secret equality comparison; its identity checks compare public action/revision values. No scanner rule or suppression changed. Informational observations remain retained, not certified harmless; local scanning and mocked reporting tests do not establish live permissions or remote CI acceptance.


## Resumed Linux reporting review —25 October2026

Fresh pinned scan77files:12critical-labelled,36warnings,360info. Raw SHA256 `a06d2f0b5e4ca3229571191cb868de91364793ee47f5d9d9c8083350840fb2e2`; source inventory `a06c2abe3389165180577fed50adf1857b2fd26960ba59c86598afe90958c55f`. Every selected source hash matches the security-corrected reporting candidate. Existing public comparison and warning-site dispositions remain applicable; added schema/CLI boundary code does not add decoder/comparison warning sites. Independent counterexamples, rather than scanner totals, exposed malformed-retained-field and chained-exception disclosure paths; both now have repaired behavior and regressions. No scanner rule/symbol/suppression changed. This is not live acceptance or a vulnerability-free claim; candidate CI must retain its own source-bound artifacts.


## B06 welcome logging contract —25 October2026

Fresh source-matched pinned scan77files/12critical-labelled/36warnings/361info. Raw report SHA256 `1f8da960c16ea6fe2c5611d63d08d845589474c7ccc20cfe00ee9f58f22e901d`; inventory `c5c792de52fb533dfb9845ade47e0193c53289cb588f54e30a54fc64b14b2165`. Existing public comparison/decoder/exact-int/open-with/import-prefix dispositions remain; no new warning/comparison site or scanner policy change. Permission-scope review and actual AWS failures remain separate from scanner labels; this is not live acceptance or vulnerability-free certification.


## Exact Powertools layer read —26 October2026

Source candidate d6d7fe94132ac964db46b2e72872a80a6a0a343d: pinned scan77files/12critical-labelled/36warnings/361info. Raw report SHA256 `d0be9611d43f761b67cc7fee0c1ab7f11baa1a398af83d0579492a3b67ba8f41`; inventory `6f98572f88d1b1afec474a9eede0b4384f12d0c3b271113f78d015a4f4bb873e`. All77 inventory hashes match; comparison with merged source150f60c shows only infrastructure/bootstrap_policies.py changed. Its sole added statement has no equality comparison, JSON parse or file-open site, so existing critical/warning dispositions remain applicable to unchanged sites; no scanner rule or suppression changed. The exact read-only external layer grant is covered by positive and negative ARN/action regressions. Counts are retained findings, not a clean-security or live deployment claim.


## Helper log lifecycle —26 October2026

Fixed Python candidate6dd7222 (same Python bytes in merged433123a): pinned scan77files/12critical-labelled/36warnings/363info. Raw report SHA256 `cd90e313966fb587c563f0097f18d997626199bd7278233048717e68a9f6d125`; source inventory `71f35692dbf1440a486dbc4e7ec989057317191cb427901d7635c742bca2e5cc`. The added helper policy composition and provider/type guards preserve the existing critical/warning sites; no scanner rules or suppressions changed. The two additional informational observations remain retained; this is not a clean-security certification. Independent review and synthesis regressions establish the intended IAM template, not live IAM propagation or complete rollback behavior.


## Operational features —27 October2026

Fixed Python source `3323a5e91838bf95266cfd3bc16fdffb79c21a1d`:82 files,13 critical-labelled,54 warning and377 informational findings. Raw SHA256 `ed8cbc498b5d4291795984828fc9947f956b721b0e70d49f422572bd8cccbc15`; inventory `990d03b04cbcf8b4258ba6b90d3f1560031898154d1e6918bf17b03e887977d8`. Root and an independent read-only agent verified all82 selected file hashes. The agent replayed the pinned comparison and JSON AST detectors against ac0f084 and the main7fe0e48 baseline, then reconciled the final three changed Python owners.

The thirteenth critical-labelled site,review_agent_features.py:297, compares a public assembly digest with approved integrity metadata,not a credential. Prior12 comparison dispositions remain applicable. Added strict Boolean checks reject numeric/string/missing operational controls; strict integer checks reject Boolean/fractional token or concurrency budgets. Operational manifest/template/seal decoders fail closed at the sanitized CLI boundary. Runtime settings parsing fails before synthesis; the final serialized metadata reader rejects malformed manifests and catches unreadable/malformed sidecars before returning a successful assembly. Independent negative tests prove both inline/sidecar errors and warnings remain failures.

Two genuine timeout warnings in the Git source-metadata calls were repaired with30-second limits. Relative to the intermediate53-warning scan,the final metadata reader adds one textual and two AST JSON findings; removing the two timeout findings gives54. Existing aggregate open/with and importlib-prefix dispositions remain unchanged. No scanner rule,symbol rename or suppression erased findings. The377 informational observations remain retained,not individually certified harmless; static policy/source review and local tests do not establish live IAM,model/tool or end-to-end acceptance.


## Repeatable operational release —27 October2026

Fixed source `95e93ba`:92 maintained Python files,28 critical-labelled,178 warning and393 informational findings. Raw report SHA256 `318f37f6b32183b08a31a4c2076fc73ed8d6b7d86c8abc2e6af526c383be849c`; inventory `964cf68ad2bae8e4174a03c0e769c3574cd7b477655b51876fb13fe62f453d06`. Independent review verified every inventory hash,passed51 focused tests on the final corrections,and previously reproduced the new comparison/JSON detector sites on the fixed expanded candidate. No scanner rule or suppression changed.

The28 critical labels comprise25 public integrity/resource/idempotency/statement-signature comparisons (the previous13 plus12 release sites) and three literal pagination-field names mistaken for hardcoded credentials. None compares authentication secret bytes. New warning groups cover28 division labels (27 pathlib joins and the existing coverage denominator guarded against nonpositive totals),strict Boolean/integer control checks,six explicit collaborator/redirect-signature parameter thresholds,and38 new JSON sites each reported by textual/AST rules. Invalid input fails closed through the release CLI or sanitized feature-receipt boundary. Aggregate open/with labels were inspected: os.open descriptors use fdopen/finally,HTTP responses use context managers,and token files remain bounded/private. Existing importlib-prefix false positives remain.

The intermediate180-warning scan exposed two real unbounded Git subprocess reads in packet source validation. Both now have30-second deadlines; final178 is exactly that reduction. Other reviewed groups remain unchanged. The393 informational observations remain retained,not individually certified harmless. Separate review found and fixed provider-resume transport,intermediate response persistence,requested-acceptance failure handling and receipt-binding gaps; scanner totals alone did not establish those fixes. This is scoped source review,not a vulnerability-free or live deployment claim.


## GitHub commissioning candidate —27 October2026

Fixed sourcea3d082c:97 maintained Python files,30 critical-labelled,194 warning,413 informational findings. Raw report SHA256508437b88b5adc56be381ace10b3e1a18ad46585e9df538e01abdbb4865239d5; inventory4e63e90ded540d70923888d59d0b9b3a0ebdbfac9ec736c385acb1b1d160fea8. Independent review verified all97 hashes and replayed the pinned comparison detector against95e93ba and this source. Exactly two added comparison labels are public asset/packet SHA integrity checks; no old site disappeared.

The16 additional warning labels comprise one pathlib join,three intentional strict numeric/Boolean guards,and seven AST/five textual JSON labels across seven fail-closed decoders. Existing3 pagination-field-name credential heuristics remain inapplicable to actual secrets. There are no new unbounded subprocess findings. All earlier dispositions remain applicable to unchanged sites; no scanner rule or suppression changed. The413 informational findings remain retained,not individually certified harmless. IAM policy validation and environment protections have their own explicit dispositions and do not derive acceptance from scanner totals.


## Immutable admin ceilings —27 October2026

Source502b392:98 maintained files,45 critical-labelled,206 warning,416 informational findings. Raw SHA256493a6f01339951f3d50d6c9c1817ec287cbf7cc8f515b69167fa4052db62b8b2; inventoryb9642f4f863a293d5bbebb4dba6fa2aecbd0b5cf43e221f278bb130dc8c71dff. Independent review verified98 hashes and replayed the pinned detector againsta3d082c. The15added comparison labels concern public IAM authorization,RoleIds,paths,attachments,boundary and signal-bucket identities,not credentials. Existing3literal pagination-field labels remain unchanged.

Warningdelta+12 is one intentionalTrue guard minusone strict-typeguard plus6text/6ASTJSON labels. Eight added fail-closed decoders and two removed JSON-copy parses reconcile the JSON delta. Invalid proposals never grant routine IAM authority or fabricate approval. No scanner rules changed;416 informational observations remain retained,not individually certified harmless. These dispositions do not prove live AWS role enforcement; source/executor counterexamples and independent review own that evidence.
