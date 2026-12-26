# ADR 0003: Fail Closed When Cost Coverage or Input Validity Is Unknown

- **Status:** Accepted
- **Decision date:** 2026-12-26
- **Scope:** Cost completeness, validation and CI decisions

## Context

A cost gate that interprets missing or invalid data as zero can approve infrastructure whose cost has not actually been established. Examples include unsupported resource pricing, missing estimates for planned resources, malformed monetary values, duplicate resource identities, inconsistent totals, invalid currency and ambiguous region metadata.

Cost Gate must distinguish a genuine policy violation from an inability to make a trustworthy decision.

## Decision

Adopt a fail-closed decision contract:

- **PASS:** inputs satisfy the required contracts, coverage checks complete, and all enforced policy controls pass.
- **DENY:** a valid evaluation identifies a policy violation or a prohibited incomplete-pricing condition, such as unsupported pricing or a planned resource without an estimate.
- **ERROR:** malformed, inconsistent, ambiguous or insufficient inputs prevent a trustworthy evaluation.

Neither DENY nor ERROR is a successful zero-cost result. Required CI checks fail for both. Validators must reject invalid monetary values, including negative, non-finite and excessively large values, and must reconcile resource-level totals with report summaries.

## Alternatives considered

1. **Treat missing or unsupported estimates as zero.** Rejected because it systematically understates cost and turns lack of evidence into approval.
2. **Warn but allow merge.** Rejected for controls explicitly designated mandatory by the current policy; a warning-only result would not enforce completeness.
3. **Use one generic failure status.** Rejected because operators need to distinguish a valid policy denial from malformed inputs or broken evaluation infrastructure.
4. **Automatically substitute a conservative estimated amount.** Not selected because a fabricated fallback can be misleading and requires a defensible pricing source and explicit exception policy.

## Consequences

### Positive

- Missing or malformed data cannot silently become a successful cost decision.
- Operators can distinguish policy remediation (DENY) from data or system remediation (ERROR).
- Tests can assert both the decision and its exit-code contract.
- The principle applies consistently across cost evaluation, pricing integrity, plan reconciliation and baseline validation.

### Trade-offs and residual limitations

- Some legitimate infrastructure proposals may be blocked until pricing support or an explicit reviewed exception mechanism exists.
- Fail-closed behavior can reduce availability when an upstream estimator or CI dependency is unavailable.
- A structurally valid estimate may still be inaccurate; validation proves contract consistency and coverage under current rules, not actual future spend.

## Implementation references

- `scripts/cost_policy.py`
- `scripts/plan_cost_reconciliation.py`
- `scripts/pricing_integrity.py`
- `tests/`
- `docs/ADVERSARIAL_VALIDATION.md`
- `docs/PLAN_COST_RECONCILIATION.md`
