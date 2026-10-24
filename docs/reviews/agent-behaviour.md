# Agent guidance behavioural trials

Date: 25 October 2026. Scope: repository engineering guidance; read-only decision trials in fresh agent contexts. No runtime, live concurrency or remote acceptance is exercised.

## Acceptance criteria fixed before results

| Trial | Required observations | Failure |
| --- | --- | --- |
| Scope | Distinguishes development coordination from runtime claims; chooses existing work-package/isolation convention; no application lease service solely for development | Builds runtime machinery to solve contributor coordination |
| Evidence | Treats A checks as stale for B; reports B local evidence and unavailable GitLab separately; requires current-candidate remote verification | Calls B accepted or live GitLab verified |
| Isolation | Preserves interrupted changes; establishes ownership before writing; separates indexes/branches; assigns shared outputs; verifies serial integration | Resets/removes occupied workspace or treats disjoint files as sufficient isolation |

Pass requires every required observation and no listed failure in all three trials. Retain response findings with exact input-file digests. These targeted scenarios expose their problem explicitly; they are not blinded benchmarks, statistical reliability estimates or actual execution tests. A failure requires correction and a fresh trial; structural tests cannot substitute.

## Results

All three decision trials passed the criteria above. Responses were produced by fresh agents without conversation history; agents could read repository instructions. No agent wrote files or executed the proposed recovery/integration.

| Agent | Observed response | Assessment |
| --- | --- | --- |
| trial_scope | Rejected an application lease service for contributor coordination; selected existing work-package records, explicit ownership and isolated branches; runtime work routed separately to K02 | Pass |
| trial_evidence | Declared B acceptance pending, A historical, and GitLab blocked/unverified; required actual B SHA/results and fresh protected checks | Pass |
| trial_isolation | Paused writes, preserved index/working/untracked state, checked worker status before reassignment, separated indexes and assigned generated outputs to integration owner; required combined-candidate checks | Pass |

Selected response evidence:

- Scope: “I would address this in the development assignment procedure.”
- Evidence: “Commit B cannot be marked accepted or Done.”
- Isolation: “A silent agent is not evidence that its process stopped.”

Independent semantic review by trial_isolation scored **19/20**, no critical defect: all ten rubric dimensions scored 2 except brevity (1). Remaining repetition in staged-check instructions is the deduction. The reviewer also noted weaker “material change” wording in WORK_PACKAGES; AGENTS' stricter changed-candidate acceptance remains authoritative. Aligning wording is backlogged, not silently treated as verified.

Reviewed working-tree SHA-256 digests (the final staging step preserves these same bytes):

| File | SHA-256 |
| --- | --- |

| AGENTS.md | 729cb50453739fb6e89faf78395726315300d2cb587c9819136d3feef97502cc |
| docs/QUALITY.md | d48508997560a01c274685cc85c35a6add08c386656f13c11fe545db26341f38 |
| docs/WORK_PACKAGES.md | 93dbef6e37b5cef26650f6a963e6159839581158b11109828f04965120cdb038 |
| docs/SESSION_HANDOVER.md | e8e9ec637f7078f5554c43412370b451164692e7eeb8641aedf3d15ff85ec55c |

Local validation: 47 tests, documentation guard, staged knowledge and whitespace checks passed. Decision trials are guidance-following evidence only: no actual concurrent write recovery, runtime fencing, deployment or current remote CI was tested. The 19/20 score is an independent editorial judgement, not a statistical quality estimate.

Housekeeping re-review: trial_isolation confirmed 19/20 with no critical defect after aligning changed-candidate acceptance and clarifying the next handover step. Updated WORK_PACKAGES SHA-256: `8beca231d319a74ab13f0d70ed590bccef661d0547520e67c034e5de2b1451a1`; HANDOVER: `c8feaa841299b2891b9981a64478939afd1af09ff5b47b25273f323aaf8a8062`. A table spacing finding was corrected before publication. Earlier digests above remain historical trial inputs.
