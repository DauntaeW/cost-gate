# Cost Gate

**Policy-driven cloud cost enforcement for Terraform infrastructure.**

Cost Gate is a FinOps automation project that evaluates proposed Terraform infrastructure changes against version-controlled cost policies before infrastructure is deployed.

It integrates Infracost with a custom policy evaluator and GitHub Actions to make infrastructure cost accountability part of the pull request workflow.

## Objectives

- Estimate monthly infrastructure costs from Terraform plans.
- Enforce environment-specific monthly cost budgets.
- Enforce independent per-resource cost limits.
- Compare proposed costs against environment-specific baselines.
- Incorporate usage-based pricing assumptions.
- Enforce cost attribution through mandatory resource tags.
- Publish cost analysis and policy violations in pull requests.
- Maintain auditable, version-controlled cost policies and baselines.

## Architecture

```text
Terraform Configuration
        |
        v
Terraform Plan
        |
        v
     Infracost
        |
        v
Cost Estimate (JSON)
        |
        v
Python Cost Policy Evaluator
        |
        +----------------------+
        |                      |
        v                      v
 Total Budget Check      Resource Cost Check
        |                      |
        +----------+-----------+
                   |
                   v
           Policy Evaluation
                   |
          +--------+--------+
          |                 |
          v                 v
       PASS              DENY
          |                 |
          v                 v
     PR Approval       Block Merge
```

## Technology Stack

| Technology | Purpose |
|---|---|
| Terraform | Infrastructure definition and planning |
| Infracost | Infrastructure cost estimation |
| Python | Custom cost policy evaluation |
| GitHub Actions | CI/CD automation and enforcement |
| JSON / YAML | Policy, configuration, and baseline management |

## Planned Capabilities

### Cost Policy Enforcement
- Environment-specific monthly spending thresholds.
- Independent per-resource spending limits.
- Machine-readable policy violations.
- Version-controlled policy configuration.

### Baseline Management
- Separate cost baselines for dev, staging, and prod.
- Baseline comparison during pull requests.
- Controlled baseline updates after trusted merges.
- Baseline integrity validation.

### Cost Attribution
- Mandatory Environment, Owner, and Project tags.
- Cost grouping by environment and owner.
- Detection of missing cost attribution.

### Usage-Based Cost Estimation
- Infracost usage configuration for costs that cannot be inferred from Terraform configuration alone.
- Documented usage assumptions and estimation limitations.

### CI/CD Integration
- Automated Terraform cost estimation.
- Policy evaluation on pull requests.
- Pull request cost reports.
- Merge-blocking policy enforcement.

## Security and Governance

The implementation will prioritize:

- Least-privilege GitHub Actions permissions.
- Read-only baseline access during pull request evaluation.
- Trusted baseline updates from protected branches.
- Version-controlled policy changes.
- Auditable cost enforcement decisions.
- No requirement for live infrastructure deployment during policy testing.

## Repository Structure

```text
.github/workflows/    GitHub Actions workflows
artifacts/            Generated reports and evidence
baselines/            Environment-specific cost baselines
config/               Infracost and environment configuration
docs/                 Architecture and engineering documentation
policies/             Cost policies and schemas
scripts/              Policy evaluation and baseline tooling
terraform/            Environment-specific Terraform fixtures
tests/                Automated tests and test fixtures
```

## Project Status

**Current phase:** Phase 0 — Project Foundations

This repository is under active development. Capabilities described above represent the intended implementation scope and should not be interpreted as completed functionality.

## Engineering Principles

1. Cost enforcement must be deterministic and testable.
2. Cost policies must be version-controlled.
3. Pull requests must not modify trusted cost baselines.
4. Cost estimates must expose their assumptions and limitations.
5. Cost attribution must be enforced consistently.
6. Policy violations must provide actionable explanations.

---

Built to demonstrate practical cloud FinOps engineering, infrastructure governance, and policy-driven automation.
