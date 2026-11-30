# Agent readiness audit — first Quality Controller trial

Date: 2026-11-30

## Scope and evidence

The first local Qwen 3.5 4B factuality trial asked the Quality Controller to report three claims about a supplied synthetic interface-testing note. The model produced keys named `claim_1` through `claim_3`; Brain rejected the response with:

> Artifact contains sections not allowed for role: claim_1, claim_2, claim_3

The raw model response was not persisted. Therefore the exact JSON nesting and field values cannot be independently reconstructed. The diagnosis below is limited to the error message and the current code contract; it does not claim to reproduce the lost response verbatim.

## Expected contract

`quality_controller` allows these top-level artifact sections only:

- `audit_report`
- `test_results`
- `release_recommendation`

The outer Brain response must be one JSON object containing `status`, `summary`, `artifact`, `evidence`, `assumptions`, `risks`, `confidence`, and `requires_human_approval`. A suitable shape for the requested three-claim audit would be:

```json
{
  "status": "draft",
  "summary": "Audited the three requested claims against the supplied note.",
  "artifact": {
    "audit_report": {
      "claims": [
        {"claim": "Save-location questions", "count": 4, "supported": true},
        {"claim": "Settings menu noticed late", "count": 2, "supported": true},
        {"claim": "Requests for Save instructions", "count": 0, "supported": true}
      ]
    }
  },
  "evidence": [],
  "assumptions": [],
  "risks": [],
  "confidence": "low",
  "requires_human_approval": true
}
```

The values above illustrate the schema and the known source facts. They are not a reconstruction of the missing model response.

## Where rejection occurs

1. `AgentBrain.dispatch` calls `json.loads` on the provider text. Since the reported error was the unexpected-artifact-sections error, parsing and the earlier required-field/type checks were passed.
2. At `agent/brain.py` lines 163–167, it checks that `artifact` is a JSON object and rejects any top-level key not present in the role's `allowed_outputs`.
3. The actual keys `claim_1`, `claim_2`, and `claim_3` did not match any of the Quality Controller's three allowed artifact sections. Validation stopped there; the orchestrator was not given a usable QC result.

## Diagnosis

- **Parser:** not the cause. The response was valid enough JSON to reach semantic contract validation.
- **Role contract:** working as designed. It prevents one role from inventing new artifact namespaces and should not be weakened.
- **Prompt/model formatting:** most likely cause. The task requested three separately numbered claims, while the system prompt only listed allowed section names. The model interpreted those claim labels as artifact-level sections instead of placing the claims inside `audit_report`.
- **Model quality:** the contract error alone does not establish whether the model's facts were correct. The separate direct-client smoke reportedly returned 4, 2, and 0, but that response did not pass the Brain role contract. Fact extraction and role-contract compliance are separate readiness results.

## Smallest safe improvement

Clarify the task prompt for the Quality Controller with one explicit envelope instruction: `artifact` must contain exactly one top-level key, `audit_report`; put all requested claims inside `audit_report.claims`. Keep the existing allowed sections and validator unchanged. Do not treat a successful JSON parse as a pass: inspect the three fact values and the corresponding “supported” judgments separately.

## How to verify on director-assigned work

Use one short, synthetic or non-sensitive assignment with a source text and a small checklist of facts. Run only the Quality Controller through the existing approved local path. Record the raw output and validation result in an isolated temporary run record. Pass only if:

1. Brain accepts the unchanged role contract.
2. `artifact.audit_report` contains the requested claim list (no `claim_N` keys at the artifact root).
3. Each count, negation, and supported/unsupported label matches the supplied source exactly.
4. Any unknown is marked unknown rather than inferred.

This trial does not establish team readiness: it found a role-contract handoff failure even though the direct-client fact extraction was reported correct. No code was changed and no new model request or test was run for this note.
