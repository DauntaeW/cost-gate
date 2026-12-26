# ADR 0002: Keep Policy Evaluation in a Dedicated Python Engine

- **Status:** Accepted
- **Decision date:** 2026-12-26
- **Scope:** Cost policy enforcement and decision reporting

## Context

Infracost produces cost estimates, but Cost Gate needs organization-specific controls that go beyond producing a cost delta. These include environment budgets, independent per-resource caps, required attribution tags, usage-assumption exposure thresholds, strict input validation and machine-readable PASS/DENY/ERROR outcomes.

The project also needs deterministic tests and the ability to evolve policy semantics independently of the estimator.

## Decision

Implement policy evaluation in a dedicated Python engine under `scripts/cost_policy.py`. The engine consumes a validated normalized report, versioned cost policy, uncertainty policy and target environment. It uses decimal arithmetic for monetary comparisons and returns structured decisions with policy identifiers, observed values, limits and explanations.

Keep estimation, report normalization, pricing integrity, plan reconciliation, attribution, baseline governance and policy evaluation as separate responsibilities with explicit data contracts.

## Alternatives considered

1. **Use Infracost thresholds alone.** Rejected because the required combination of environment budgets, per-resource caps, attribution enforcement, uncertainty exposure and governed policy versions is broader than a simple estimator threshold.
2. **Encode all policy in GitHub Actions YAML.** Rejected because workflow expressions are not an appropriate policy engine: they are difficult to unit test, reuse, validate and produce structured domain-specific errors from.
3. **Implement policy in Terraform validation language.** Rejected because policy evaluation is downstream of the Terraform plan and cost estimate; Terraform configuration is not the right place to validate estimator output and cost aggregation.
4. **Build a separate service/API.** Rejected because a hosted service would add deployment, identity, availability and operational complexity to a project designed to run as a self-contained CI gate.

## Consequences

### Positive

- Policy semantics are testable independently of GitHub Actions orchestration.
- The same evaluator can be reused by PR workflows, deterministic checks and integrated acceptance tests.
- Decimal arithmetic and strict validation reduce ambiguity in monetary decisions.
- Machine-readable outcomes let workflows distinguish a valid policy denial from an evaluation failure.

### Trade-offs and residual limitations

- The team owns the evaluator, schemas, compatibility and regression tests.
- New policy fields require schema, evaluator, weakening-classifier and test updates.
- Python runtime and dependencies must be pinned and maintained.
- CI remains the execution and enforcement environment; this is not a continuously running policy service.

## Implementation references

- `scripts/cost_policy.py`
- `policies/cost-policy.json`
- `policies/estimation-uncertainty-policy.json`
- `tests/`
- `docs/COST_POLICY.md`
