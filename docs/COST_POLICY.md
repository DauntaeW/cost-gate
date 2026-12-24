# Cost Policy and Enforcement Contract

## 1. Purpose

Cost Gate evaluates proposed Terraform infrastructure changes against version-controlled cost policies before infrastructure is deployed.

The policy engine enforces:
- Environment-level monthly cost budgets.
- Individual resource monthly cost limits.
- Mandatory cost attribution tags.
- Estimation transparency and documented usage assumptions.

## 2. Policy Versioning

The policy is defined in `policies/cost-policy.json`.

- `policy_version` follows semantic versioning.
- Policy changes must be committed and reviewed through Git.
- Every evaluation must record the policy version used.
- Policy changes must not silently modify existing baseline records.

## 3. Cost Evaluation

All cost calculations use USD and a monthly billing period.

### 3.1 Environment Budget

The environment budget applies to the estimated total monthly cost of the proposed infrastructure state.

Example:

| Environment | Maximum monthly cost |
|---|---:|
| dev | $100 |
| staging | $300 |
| prod | $1,000 |

Enforcement:

- Total estimated cost less than or equal to the budget: PASS.
- Total estimated cost greater than the budget: DENY.

The budget applies to the projected environment cost, not merely the cost increase introduced by the pull request.

### 3.2 Resource-Level Limits

Every resource is evaluated independently.

The applicable resource limit is selected in this order:

1. Resource-type-specific cap, when configured.
2. Environment default resource cap, otherwise.

Example:

A dev environment has a default resource cap of $50.

If `aws_instance` has a configured cap of $75, that resource type uses $75 instead of $50.

A resource exceeding its applicable cap causes DENY, even if the environment remains within its total budget.

### 3.3 Comparison Rules

- Values are evaluated using their full numeric precision.
- Currency formatting and rounding are for reporting only.
- Equality with a configured limit is allowed.
- A missing or invalid cost value must never be interpreted as zero.

## 4. Resource Attribution

Every in-scope resource must include:

| Tag | Purpose |
|---|---|
| Environment | Identifies the deployment environment |
| Owner | Identifies the responsible team or individual |
| Project | Identifies the owning project |

The Environment tag must match the environment being evaluated.

Allowed values:
- `dev`
- `staging`
- `prod`

Missing required tags or invalid Environment values cause DENY.

Tag comparisons are case-sensitive.

## 5. Baseline Management

Baselines represent trusted cost snapshots for individual environments.

Pull request evaluations:
- Read the existing environment baseline.
- Compare proposed costs against the baseline.
- Must not modify baseline files.

Trusted default-branch workflows:
- May update the baseline after a successful merge.
- Must record the source commit and update timestamp.
- Must validate baseline integrity before accepting an update.

Baseline comparison is separate from absolute budget enforcement.

## 6. Estimation Assumptions and Uncertainty

Infracost estimates are projections, not actual AWS billing data.

Evaluations must preserve or document:
- Usage-based pricing assumptions.
- Resources with incomplete or unsupported pricing.
- Excluded costs and known estimation limitations.
- Relevant pricing assumptions and estimation uncertainty.

Unknown or incomplete pricing must not silently pass as zero cost.

## 7. Evaluation Outcomes

The policy engine must distinguish these outcomes:

| Outcome | Meaning | CI behavior |
|---|---|---|
| PASS | All applicable policies satisfied | Success |
| DENY | One or more policy violations | Failure |
| ERROR | Evaluation could not be completed reliably | Failure |

Examples:

- Monthly budget exceeded: DENY.
- Resource cap exceeded: DENY.
- Required tag missing: DENY.
- Invalid policy configuration: ERROR.
- Missing or malformed cost data: ERROR.

A policy violation must include:
- Policy identifier.
- Environment.
- Affected resource, when applicable.
- Observed value.
- Configured limit.
- Actionable explanation.

## 8. Security and Trust Boundaries

- Pull request workflows must not modify trusted baselines.
- Untrusted pull requests must not receive privileged secrets.
- Baseline updates must run only in trusted workflows.
- Policy and baseline changes must remain auditable through Git history.

## 9. Scope Boundaries

Cost Gate initially evaluates Terraform plans using Infracost.

It does not:
- Deploy infrastructure.
- Replace AWS Cost Explorer or billing data.
- Guarantee exact future AWS charges.
- Treat estimates as actual consumption.
- Depend on Infracost Cloud trial-only policy features.


## 10. Usage-Assumption Exposure Policy

The separately versioned `policies/estimation-uncertainty-policy.json` defines the maximum share of total monthly estimated cost represented by usage-based components. Values are ratios from 0 through 1 and are configured independently for dev, staging, and prod. This separate contract preserves the exact cost-policy bytes used by baseline integrity validation.

The evaluator calculates aggregate resource `usage_monthly_cost_usd` divided by the reconciled total estimate. Exceeding the environment threshold produces DENY (`COST-ESTIMATION-001`). The result includes the measured amount, ratio, threshold, and affected resource count.

This is a measurable usage-assumption exposure control, not a statistical confidence score. Unsupported pricing remains an evaluation error under the existing fail-closed contract. The evaluator records both the cost-policy version and uncertainty-policy version in its result.

## 11. Pricing integrity policy

The separately versioned `policies/pricing-integrity-policy.json` governs pricing provenance without changing the exact `cost-policy.json` bytes bound to trusted baselines. It pins the estimator identity/version, limits estimate age to 24 hours, and defines the expected AWS region for each environment.

Cost Gate distinguishes the timestamp when an estimate was generated from the timestamp when the underlying AWS pricing catalog was updated. The current Infracost CLI JSON contract does not expose the latter, so results explicitly report catalog freshness as `unverifiable` with a warning. Unknown catalog freshness is not silently labelled fresh. Estimate age, estimator identity/version, and region are validated fail-closed.
