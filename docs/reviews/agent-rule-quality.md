# Agent rule quality gate

Scope: AGENTS.md and its supporting instructions. Reassess after substantive rule changes. This gate assesses repository engineering policy, not application behaviour.

## Passing threshold

Require all automated checks, at least **18/20** in independent review, and no critical defect. Score each dimension 0 (absent/conflicting), 1 (material weakness) or 2 (clear and usable). The implementing agent must not approve its own semantic score.

| Dimension | Evidence required for 2 |
| --- | --- |
| Agent audience | Direct instructions to agents; no human-oriented process essay |
| Actionability | Each rule tells the agent what to do |
| Purpose | Each rule connects a failure mode to the desired outcome |
| Brevity | Detail is linked; no redundant policy catalogue |
| Consistency | No contradictory obligations in the reviewed instruction path |
| Authority | Requirements, decisions, contracts and progress have clear owners |
| Concern separation | Repository maintenance policy does not claim runtime enforcement |
| Concurrency | Writer isolation, integration ownership and interruption are covered |
| Evidence | Candidate-specific results, limitations and acceptance are distinct |
| Maintainability | Rules have owners, one entry point and a revision-based learning policy |

Critical defects: contradictory required actions; unsafe shared-writer instructions; permission to bypass acceptance; contributor checks presented as runtime proof; or conflicting rule sources. Any critical defect fails regardless of score. Record reviewed file digests, findings and limitations; a score applies only to that revision. Unknowns are not a pass.

## Automated check

`tests/test_agent_rules.py` runs through `make test` and both CI adapters' existing `make check`. It limits AGENTS.md to 700 whitespace-delimited words, eight sections and 150 words per section; checks a founding rule, one reason and instruction body per section; checks named local references; and requires CLAUDE.md to import the single source.

These are deliberate size/structure limits, not a language-quality classifier. They cannot detect semantic contradictions, missing requirements or weak instructions. The independent rubric supplies that review; no automated semantic or remote approval enforcement is claimed. Change a limit only with an explicit reviewed rationale.

## Independent review — 24 October 2026

Reviewer: score_rules (read-only agent). Result: **18/20; pass; no critical defect**.

Agent audience, actionability, purpose, consistency, authority, concern separation, concurrency and evidence: 2 each. Brevity and maintainability: 1 each. Supporting QUALITY.md and SESSION_HANDOVER.md repeat obligations and could drift; prefer links when next editing those sections. WORK_PACKAGES.md's material-change wording could more closely mirror the stricter changed-candidate acceptance rule; it does not override it.

Reviewed SHA-256 digests:

| File | SHA-256 |
| --- | --- |
| AGENTS.md | 79f801e457ca11b1f19092ae236fd87af5923e80d7f7bfbc2182b712efcdd0e2 |
| docs/WORK_PACKAGES.md | 93dbef6e37b5cef26650f6a963e6159839581158b11109828f04965120cdb038 |
| docs/QUALITY.md | ad04dfdc7b04126f975a9bbad53ea1692f72182214ee2990303625b4311e1576 |
| docs/SESSION_HANDOVER.md | 60deb4a2c4b93d3eab56b2e232153b179560eaf3aec8a5fad92aa9fd37f14096 |

The three rule tests and full 47-test suite passed locally. Ruff lint/format for the added test, size, documentation and staged knowledge checks passed. This review is not remote CI or protected acceptance. No runtime capability is established.

## Authoring reference

Adopt the principles in OpenAI's [Rethinking skills and prompts](https://developers.openai.com/blog/rethinking-skills-and-prompts-for-gpt-6-astra) (reviewed 24 October 2026): concise contextual instructions, progressive disclosure and explicit completion/decision boundaries. Avoid mandatory reading unrelated to the task. Our compact `Why: failure mode; desired outcome` convention is a project choice, not an OpenAI syntax requirement. Goals guide implementation; ownership/safety/acceptance boundaries constrain it. Retain inspectable evidence matched to the claim. Word limits guard bloat; they do not prove quality.

The earlier 18/20 review is historical: subsequent rationale and reading-guidance changes require a new semantic review. Automated checks alone do not renew that score.
