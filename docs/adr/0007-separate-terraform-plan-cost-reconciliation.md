# ADR 0007: Reconcile Terraform Plans Separately from Cost Estimation

- **Status:** Accepted
- **Decision date:** 2026-12-26
- **Scope:** Completeness and identity of cost estimates

## Context

A cost report can be internally consistent and still omit a resource present in the proposed Terraform plan. Checking that resource totals add up to the report summary proves arithmetic consistency, not inventory completeness.

Cost Gate therefore needs an independent check that the resources Terraform intends to manage are represented by the estimator output and that resource identities and types agree.

## Decision

Implement a dedicated plan-to-cost reconciliation engine in `scripts/plan_cost_reconciliation.py`. It consumes Terraform plan JSON and a normalized Infracost report as separate inputs.

The engine recursively traverses `planned_values.root_module` and child modules, excludes data sources, and matches exact managed-resource addresses and types. It detects missing estimates, unsupported resources, duplicate identities, estimate-only resources, type mismatches and relevant region inconsistencies.

The contract is deliberately conservative: one plan and one normalized report are reconciled at a time. Missing estimates and unsupported pricing produce DENY; ambiguous or structurally inconsistent identities and metadata produce ERROR. Delete-only resources are excluded from the proposed inventory, while replacements remain in scope.

## Alternatives considered

1. **Trust Infracost report totals and resource list alone.** Rejected because the estimator cannot prove its own completeness against the Terraform plan inventory.
2. **Merge reconciliation into the cost policy evaluator.** Rejected because inventory identity/completeness and business policy are separate responsibilities with different inputs and failure semantics.
3. **Compare only resource counts or types.** Rejected because counts and types cannot reliably distinguish individual module/resource instances; exact Terraform addresses are needed.
4. **Treat unsupported resources as zero or warning-only.** Rejected because the resulting total would be incomplete and potentially misleading.
5. **Guess ambiguous provider regions or merge multiple plans.** Rejected because guessing can silently associate a resource with the wrong pricing context.

## Consequences

### Positive

- A valid cost summary is not mistaken for proof of complete resource coverage.
- Missing and unsupported estimates are explicit, actionable outcomes.
- Duplicate, unexpected and mismatched identities are detected.
- The reconciliation engine can be tested independently and reused in the integrated acceptance matrix.

### Trade-offs and residual limitations

- Dynamic, missing or ambiguous provider region configuration is rejected rather than inferred.
- Multi-provider/multi-region plans require a future explicit contract; the current engine does not merge them.
- The resource inventory is based on Terraform planned values and the current Infracost normalized-report contract.
- New Terraform plan schema versions and resource identity semantics require compatibility tests.

## Implementation references

- `scripts/plan_cost_reconciliation.py`
- `tests/test_plan_cost_reconciliation.py`
- `.github/workflows/cost-gate-pr.yml`
- `scripts/phase6_acceptance.py`
- `docs/PLAN_COST_RECONCILIATION.md`
