# ADR 0006: Require Deterministic, Canonical Policy Evaluation

- **Status:** Accepted
- **Decision date:** 2026-12-26
- **Scope:** Reproducibility, machine-readable decisions and CI evidence

## Context

Cost Gate decisions must be explainable and suitable for audit. If identical inputs produce different output bytes because of unstable ordering, monetary formatting or hidden runtime variation, it becomes harder to detect regressions, compare evidence or establish whether a policy result changed for a legitimate reason.

A passing unit test alone does not demonstrate that the evaluator emits repeatable results across repeated executions.

## Decision

Use canonical JSON serialization with stable key ordering and consistent monetary formatting in the relevant engines. Provide a deterministic validation harness that invokes the same policy evaluator five times with identical report, policy, uncertainty-policy and environment inputs.

The harness validates status/exit-code consistency, compares output bytes, computes SHA-256 hashes and emits structured evidence. The acceptance condition requires all five outputs to be byte-identical.

Pin critical runtime/tool/action versions in CI and preserve run-level evidence artifacts according to configured retention.

## Alternatives considered

1. **Compare only parsed JSON objects.** Rejected because semantically equivalent objects can differ in byte representation, ordering or formatting; byte-level equality is a stronger regression signal for this contract.
2. **Run the evaluator once.** Rejected because a single run cannot expose nondeterminism between repeated executions.
3. **Normalize output only in the workflow.** Rejected because canonical serialization belongs in the producing engines and should be testable independently of workflow presentation.
4. **Require deterministic output from every external tool.** Not selected as an unconditional guarantee; external estimator output is validated and normalized, while the deterministic harness targets repeated policy evaluation over fixed normalized inputs.

## Consequences

### Positive

- Identical inputs can be checked for byte-identical decisions.
- Stable JSON ordering and monetary representation reduce noisy diffs.
- SHA-256 hashes provide concise evidence of output identity.
- Regression testing can detect accidental nondeterminism.

### Trade-offs and residual limitations

- Canonical serialization must be maintained across all output-producing code paths.
- Adding timestamps, random identifiers or environment-specific data to the deterministic output would break equality and must be handled deliberately.
- Reproducibility of the policy evaluator does not guarantee that future external Infracost pricing data will be identical.
- Pinned versions reduce uncontrolled drift but require periodic security and compatibility review.

## Implementation references

- `scripts/deterministic_policy_check.py`
- `.github/workflows/deterministic-validation.yml`
- `scripts/cost_policy.py`
- `docs/DETERMINISTIC_EXECUTION.md`
