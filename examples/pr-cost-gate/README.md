
# PR Cost Gate Workload

## Purpose

This Terraform root is the dedicated workload for demonstrating Cost Gate enforcement in pull requests.

It is intentionally separate from the Terraform test fixtures.

## Workload Contract

- Target environment: `dev`
- Region: `us-east-1`
- Terraform root: `examples/pr-cost-gate`
- Cost policy: `policies/cost-policy.json`
- Cost estimator: Infracost CLI v2.23.0
- Normalized report version: `1.0.0`

## Evaluation

The pull request workflow will:

1. Generate a Terraform plan for the base revision.
2. Generate a Terraform plan for the proposed revision.
3. Estimate both plans with Infracost.
4. Normalize both cost reports.
5. Compare resource costs using Terraform addresses.
6. Evaluate the proposed report against the dev cost policy.
7. Publish the monthly cost delta and policy results in the pull request.

## Enforcement

The proposed infrastructure state must satisfy:

- The dev monthly budget.
- The applicable individual resource cost limits.
- Mandatory Environment, Owner, and Project attribution tags.
- Complete and supported pricing information.

A policy DENY or evaluation ERROR must fail the cost-gate status check.

## Security Boundary

- Terraform plans are generated for cost estimation only.
- No infrastructure is deployed.
- Mock credentials are used for plan-only execution.
- Pull request evaluations cannot modify trusted cost baselines.
- Privileged secrets must not be exposed to fork pull requests.
