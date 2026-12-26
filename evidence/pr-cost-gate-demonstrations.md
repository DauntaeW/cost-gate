# Evidence EG-01–EG-03: Pull-Request Cost Gate Demonstrations

## Purpose

These pull requests demonstrate the primary user-facing contract: proposed Terraform changes are estimated before merge, cost policy is evaluated, and the GitHub check blocks changes that violate enforced controls.

## Demonstrations

| ID | Pull request | Scenario | Expected / recorded outcome |
|---|---|---|---|
| EG-01 | [PR #1](https://github.com/DaunteW/cost-gate/pull/1) | Valid proposal within policy | PASS |
| EG-02 | [PR #2](https://github.com/DaunteW/cost-gate/pull/2) | Proposed monthly total exceeds environment budget; resource cap also exceeded | DENY |
| EG-03 | [PR #3](https://github.com/DaunteW/cost-gate/pull/3) | Individual resource exceeds its cap while aggregate cost remains below environment budget | DENY |

## What these prove

### EG-01 — Valid proposal

A valid cost report that satisfies the configured policy can pass the cost gate. This establishes the positive path; the gate is not configured to reject every infrastructure change.

### EG-02 — Environment budget exceeded

The proposed environment total exceeds its configured monthly budget. The policy evaluator returns a denial, and the required PR check prevents normal protected-branch merge until the proposal is corrected or a separately governed policy change is approved.

### EG-03 — Resource cap independently enforced

The proposal remains below the environment-wide budget, but an individual resource exceeds its applicable cap. The resource-level control independently denies the proposal. This demonstrates that the resource cap is not merely a restatement of the aggregate budget.

## Review pointers

Inspect the linked pull requests for the proposed change, PR conversation, checks and workflow runs. The relevant implementation is in:
- `policies/cost-policy.json`
- `scripts/cost_policy.py`
- `.github/workflows/cost-gate-pr.yml`
- [Cost Policy](../docs/COST_POLICY.md)

## Evidence limitations

These are historical demonstrations against the policy and fixture configuration at the time of execution. They do not establish current AWS prices or actual deployed spend. Use each PR's exact check run and commit SHA when independently reviewing the result.
