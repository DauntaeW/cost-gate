# ADR 0001: Use Infracost as the Terraform Cost Estimation Engine

- **Status:** Accepted
- **Decision date:** 2026-12-26
- **Scope:** Terraform cost estimation in CI

## Context

Cost Gate needs a repeatable way to estimate the monthly cost impact of Terraform changes before merge. Building a complete AWS pricing engine would require maintaining service catalogs, regional price dimensions, usage models, discounts and frequent pricing updates. The project also needs estimates that can be associated with Terraform resource addresses and reviewed in pull requests.

The system is intentionally a CI policy gate, not an AWS billing ingestion platform. The estimator must fit a plan-based workflow and provide machine-readable output that can be validated and normalized before policy evaluation.

## Decision

Use Infracost CLI v2.23.0 as the cost estimation engine for Terraform plan JSON. Pin the CLI version in CI, validate the expected output contract, and convert its output into Cost Gate's normalized monthly USD report before policy evaluation.

Use `infracost-usage.yml` to declare selected consumption assumptions that cannot be reliably inferred from Terraform configuration alone. Treat unsupported pricing and missing estimates as explicit control outcomes rather than silently assigning zero cost.

## Alternatives considered

1. **Build a native AWS pricing engine.** Rejected because maintaining service pricing, price dimensions, regional variation and usage semantics would greatly expand scope and create a separate pricing-data maintenance burden.
2. **Use AWS Cost Explorer or billing exports.** Rejected for pre-merge evaluation: these sources describe historical or current spend and do not directly price an uncreated Terraform proposal.
3. **Use a second commercial estimator.** Not selected because a second estimator adds integration complexity and reconciliation questions without being necessary for the project's current demonstration scope.
4. **Estimate from Terraform resource counts and static rates.** Rejected because this would be too coarse for meaningful resource-level and usage-aware cost decisions.

## Consequences

### Positive

- Provides Terraform-aware cost estimation and machine-readable resource-level results.
- Keeps pricing acquisition separate from Cost Gate's policy and governance logic.
- Allows usage assumptions to be version-controlled and reviewed.
- Lets Cost Gate focus on validating, reconciling, governing and enforcing estimates.

### Trade-offs and residual limitations

- An estimate is not an AWS invoice or guarantee of actual consumption cost.
- Usage quantities must be supplied and maintained where they cannot be inferred.
- Pricing coverage and supported dimensions depend on Infracost.
- The current output contract does not expose an authoritative AWS pricing-catalog update timestamp; catalog freshness is reported as unverifiable.
- The pinned CLI version must be deliberately reviewed and upgraded through regression testing.

## Implementation references

- `infracost-usage.yml`
- `.github/workflows/cost-gate-pr.yml`
- `.github/workflows/infracost-inspection.yml`
- `docs/ESTIMATION_MODEL.md`
- `docs/PLAN_COST_RECONCILIATION.md`
