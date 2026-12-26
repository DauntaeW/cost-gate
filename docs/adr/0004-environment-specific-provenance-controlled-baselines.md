# ADR 0004: Use Environment-Specific, Provenance-Controlled Baselines

- **Status:** Accepted
- **Decision date:** 2026-12-26
- **Scope:** Baseline snapshots and cost comparison

## Context

Cost Gate needs a reference point for proposed cost changes, but development, staging and production represent different workloads and risk tolerances. A single shared baseline would blur those differences. Baselines also become security-sensitive inputs: an unreviewed or replayed snapshot could distort cost comparisons or conceal policy drift.

A baseline must therefore identify the environment and the exact policy and source revision used to generate it.

## Decision

Maintain separate baseline snapshots for `dev`, `staging` and `prod`. Each snapshot includes schema/environment identity, generation timestamp, source Git commit, cost-policy version and exact-byte SHA-256, currency, monthly total, estimator metadata and resource inventory.

Generate baselines from normalized, validated Infracost reports. Validate all environments, policy binding, source-commit ancestry and monotonic timestamps. PR evaluation reads trusted baseline material but does not mutate it.

The trusted baseline update workflow runs from main, is serialized and produces a proposal artifact. A maintainer reviews and submits baseline changes through a normal pull request; the workflow does not push directly to protected main.

## Alternatives considered

1. **One baseline shared across all environments.** Rejected because environment resource sets and expected costs differ.
2. **Generate a fresh baseline automatically on every PR.** Rejected because a proposed change could redefine its own comparison point.
3. **Allow the PR workflow to update baselines.** Rejected because evaluation and trust-anchor mutation must be separate operations.
4. **Store only a total monthly amount.** Rejected because resource-level inventory, attribution and provenance are needed to explain and validate the baseline.
5. **Use current AWS billing as the only baseline.** Not selected because billing data represents deployed spend, not necessarily the same modeled Terraform inventory, and is outside this project's deploy-free fixture scope.

## Consequences

### Positive

- Environment comparisons remain meaningful and independently reviewable.
- Baseline snapshots are bound to the exact cost-policy bytes and source history.
- Baseline generation is separated from PR evaluation.
- Provenance validation can detect replay, unrelated source history and timestamp rollback.

### Trade-offs and residual limitations

- Baselines require deliberate regeneration after an approved cost-policy change.
- The update and review process adds operational steps.
- Fixture-generated baselines are controlled reference estimates, not actual AWS account spend.
- Git ancestry and timestamps establish repository provenance under the trusted GitHub model; they are not external cryptographic attestations.

## Implementation references

- `baselines/`
- `scripts/baseline_generator.py`
- `scripts/baseline_validator.py`
- `scripts/baseline_governance.py`
- `.github/workflows/baseline-integrity.yml`
- `docs/BASELINE_MANAGEMENT.md`
