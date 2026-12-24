
# Cost Estimation Model, Assumptions, and Uncertainty

## 1. Purpose

Cost Gate uses Infracost CLI v2.23.0 to estimate the projected monthly cost of Terraform-managed infrastructure.

These estimates provide an input to automated cost policy enforcement.

They are projections, not actual AWS billing data or guarantees of future charges.

All normalized cost reports use USD and a monthly billing period.

## 2. Estimation Pipeline

The estimation pipeline is:

1. Terraform configuration defines the proposed infrastructure.
2. Terraform generates a plan.
3. Terraform converts the plan into JSON.
4. Infracost scans the plan JSON and retrieves applicable pricing.
5. Infracost produces a JSON cost estimate.
6. Cost Gate validates the Infracost output contract.
7. The normalization adapter extracts resource and component costs.
8. Resource totals are reconciled against the Infracost summary.
9. Normalized reports are made available to the cost policy engine.

The normalization adapter uses decimal arithmetic to avoid floating-point rounding errors.

## 3. Usage-Based Pricing Assumptions

Some AWS costs cannot be reliably inferred from Terraform configuration alone.

Cost Gate uses `infracost-usage.yml` to provide explicit monthly usage assumptions.

The current S3 fixture uses the following synthetic assumptions:

| Usage dimension | Assumption |
|---|---:|
| Standard storage | 50 GB |
| Tier 1 requests | 10,000/month |
| Tier 2 requests | 100,000/month |

These values are test inputs, not production telemetry or measured AWS consumption.

### 3.1 Verified Cost Impact

The CI integration verifies the difference between estimates with and without usage assumptions.

| Cost component | Additional monthly cost |
|---|---:|
| Standard storage | $1.15 |
| Tier 1 requests | $0.05 |
| Tier 2 requests | $0.04 |
| **Total additional cost** | **$1.24** |

The CI workflow verifies that usage assumptions increase the estimate by exactly $1.24/month.

It also verifies that the HCL-based estimate and Terraform plan JSON estimate reconcile when both use the same assumptions.

### 3.2 Usage Assumption Governance

Usage assumptions must:

- Be maintained in version control.
- Identify the resource they apply to.
- Document the assumed usage quantity and billing period.
- Be reviewed when infrastructure behavior or expected consumption changes.
- Be identified as assumptions rather than measured usage.

Missing usage assumptions may cause estimated costs to be lower than actual consumption.

## 4. Cost Calculation and Normalization

Cost Gate normalizes each resource into:

- Base monthly cost.
- Usage-based monthly cost.
- Total monthly cost.
- Individual cost components.
- Terraform resource address.
- Resource type.
- Resource tags.
- Pricing support status.

The resource total is calculated as:

`monthly_cost = base_monthly_cost + usage_monthly_cost`

Nested subresources are traversed recursively.

Each extracted component contributes to the normalized resource total exactly once.

Parent and child costs must not be double-counted.

The sum of normalized resource costs must equal the Infracost summary total.

A reconciliation failure causes normalization to fail.

## 5. Unsupported and Incomplete Pricing

Not every Terraform resource or AWS pricing dimension is necessarily supported by Infracost.

Cost Gate preserves the pricing support status in normalized reports.

An unsupported resource must not be interpreted as having zero cost.

The policy evaluation layer must treat unsupported or incomplete pricing as an evaluation error unless an explicitly reviewed exception is implemented.

Missing, malformed, or inconsistent pricing data must not silently pass cost enforcement.

## 6. Estimation Uncertainty and Limitations

Cost estimates are affected by several variables:

| Uncertainty source | Potential impact |
|---|---|
| Usage assumptions | Actual storage, requests, or throughput may differ |
| Data transfer | Transfer volumes and destination patterns may be unknown |
| Regional pricing | Prices vary by AWS region |
| Pricing changes | AWS pricing can change after an estimate is generated |
| Resource utilization | Actual operating hours or consumption may differ |
| Discounts | Savings Plans, Reserved Instances, and negotiated discounts may affect actual charges |
| Unsupported pricing | Some resources or components may not receive complete estimates |
| External services | Costs outside the scanned Terraform inventory may be excluded |

The estimate should therefore be treated as a decision-support input, not a billing forecast with guaranteed accuracy.

## 7. Explicit Scope Boundaries

The current implementation estimates Terraform-managed infrastructure represented in the scanned projects.

It does not claim to calculate:

- Actual AWS account expenditure.
- Historical consumption.
- All data transfer charges.
- Every possible AWS service charge.
- Organization-wide consolidated billing.
- Guaranteed savings from commitments or negotiated discounts.

Additional cost dimensions may be incorporated as the project evolves.

## 8. CI Validation and Evidence

The Infracost Inspection workflow validates:

- Infracost JSON output against the version-controlled schema.
- Normalization of all seven cost fixtures.
- Resource-level cost extraction.
- Base and usage cost aggregation.
- Nested subresource handling.
- Reconciliation against Infracost summary totals.
- Rejection of missing and malformed pricing.
- Rejection of unsupported currencies.
- Usage assumption cost impact.
- HCL and Terraform plan JSON estimate consistency.

Synthetic fixtures provide deterministic validation without deploying AWS infrastructure.

## 9. Engineering Requirements

The following requirements govern future cost policy implementation:

1. Unknown pricing must never silently become zero.
2. Usage assumptions must remain explicit and reviewable.
3. Resource totals must reconcile with source estimates.
4. Currency and billing period must remain consistent.
5. Unsupported pricing must be visible to policy evaluation.
6. Estimation limitations must be disclosed in reports.
7. Policy enforcement must distinguish estimation errors from genuine budget violations.

## 10. Versioning

The current estimator is Infracost CLI v2.23.0.

The normalization report contract is version 1.0.0.

Changes to the estimator, output schema, normalization behavior, or usage assumptions must be reviewed and validated through CI.

Estimator upgrades must rerun the fixture and reconciliation tests before adoption.

## 11. Measurable Estimation Uncertainty Controls

Cost Gate does not assign a statistical confidence percentage to Infracost estimates. The estimator does not provide a statistical confidence interval, and Cost Gate must not invent one.

Phase 6A measures the share of total estimated monthly cost represented by usage-based cost components:

`usage_assumption_ratio = aggregate_usage_monthly_cost / total_monthly_cost`

This is an exposure indicator, not a probability that the estimate is accurate.

The separately versioned `policies/estimation-uncertainty-policy.json` configures the maximum ratio independently for each environment. It is deliberately separate from `policies/cost-policy.json`, whose exact bytes are SHA-256-bound to trusted baseline snapshots.

| Environment | Maximum usage-assumption ratio |
|---|---:|
| dev | 25% |
| staging | 20% |
| prod | 10% |

A ratio greater than the configured maximum produces DENY with policy ID `COST-ESTIMATION-001`. Equality is permitted. A zero-cost report has a ratio of zero only when aggregate usage cost is also zero; inconsistent values are rejected.

The evaluation result records the aggregate usage-assumption cost, total estimate, measured ratio, configured maximum, number of resources with non-zero usage costs, and pricing completeness. Unsupported or unpriced resources remain fail-closed through existing normalized-report validation and cannot be treated as zero-cost resources.

The ratio uses the normalized report's `usage_monthly_cost_usd` field. It therefore measures usage-based cost components represented in the Infracost report; it does not measure omitted consumption, unknown data-transfer patterns, discounts, utilization uncertainty, or costs outside the scanned Terraform inventory. Those limitations remain explicit.

## 12. Pricing freshness and provenance controls (Phase 6B)

Every Terraform-plan estimate receives a separate pricing metadata document. It records the UTC estimate-generation timestamp, the pinned Infracost CLI identity/version, the AWS pricing region extracted from Terraform plan JSON, and Terraform plan format/tool versions. The timestamp is generated by the metadata adapter at estimate processing time; it is not represented as an AWS pricing-catalog update timestamp.

The pricing-integrity policy pins Infracost CLI 2.23.0, sets a maximum estimate age of 24 hours, and requires us-east-1 for dev, staging, and prod in the current fixtures. An estimate older than the configured age, a missing or timezone-naive timestamp, a different estimator version, or a region mismatch fails closed with an ERROR outcome.

**Catalog freshness limitation:** Infracost CLI v2.23.0 JSON does not expose an authoritative AWS pricing-catalog update timestamp. Cost Gate therefore records catalog freshness as `unverifiable` and emits an explicit warning. It does not infer catalog freshness from the estimate-generation time. A future estimator/source that provides a verifiable catalog timestamp can extend this contract.
