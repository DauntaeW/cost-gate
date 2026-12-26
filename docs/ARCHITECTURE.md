# Cost Gate Architecture

## 1. Purpose and scope

This document describes the implemented Cost Gate architecture as of Phase 6 completion. Cost Gate is a pull-request cost-control system for Terraform-managed infrastructure. It estimates proposed monthly costs, validates the completeness and provenance of those estimates, evaluates versioned policy, and reports a machine-readable decision to GitHub Actions.

Cost Gate is a CI policy gate. It does not deploy infrastructure, execute Terraform apply, ingest AWS billing, or enforce runtime spending limits.

## 2. Architectural objectives

- Evaluate infrastructure cost before merge.
- Apply absolute environment budgets and independent resource caps.
- Require Environment, Owner and Project attribution.
- Make usage assumptions explicit and measure their cost exposure.
- Reject unsupported, incomplete, inconsistent or untrusted estimates.
- Compare proposed resources against trusted environment baselines.
- Govern policy and baseline changes independently of ordinary PR evaluation.
- Produce deterministic, auditable outcomes and CI evidence.

## 3. System context

```mermaid
flowchart LR
    Engineer[Engineer] --> PR[Pull request to main]
    PR --> CG[Cost Gate workflows]
    CG --> TF[Terraform plan]
    TF --> IC[Infracost estimate]
    IC --> PE[Validation and policy engines]
    PE --> GH[Required GitHub status checks and PR report]
    GH -->|PASS| Merge[Eligible for protected-branch merge]
    GH -->|DENY / ERROR| Block[Merge blocked by required checks]
    Maintainer[Maintainer] --> Governance[Policy / baseline review workflows]
    Governance --> Main[(Protected main)]
    Main --> CG
```

The GitHub branch protection/ruleset configuration is an external enforcement dependency: Cost Gate publishes required check results, while GitHub branch protection determines whether a PR may merge.

## 4. Component architecture

| Component | Implementation | Responsibility |
|---|---|---|
| PR orchestration | `.github/workflows/cost-gate-pr.yml` | Checks out base and proposed revisions, plans both, estimates, validates and publishes results |
| Terraform planning | Terraform 1.15.8 | Creates non-applying plans and plan JSON |
| Cost estimation | Infracost CLI v2.23.0 | Estimates monthly costs from Terraform plan JSON |
| Usage assumptions | `infracost-usage.yml` | Supplies explicit usage quantities not inferable from configuration alone |
| Report adapter | `scripts/infracost_report.py` | Validates raw output, normalizes resources/components and reconciles totals |
| Cost policy engine | `scripts/cost_policy.py` | Enforces budgets, resource caps, required tags and usage-assumption exposure |
| Plan reconciliation | `scripts/plan_cost_reconciliation.py` | Matches Terraform planned managed resources to estimated resources |
| Pricing metadata | `scripts/pricing_metadata.py`, `scripts/pricing_integrity.py` | Creates and validates estimator, timestamp and region provenance |
| Baseline tooling | `scripts/baseline_generator.py`, `baseline_validator.py`, `baseline_governance.py` | Generates, validates and governs trusted environment snapshots |
| Policy governance | `scripts/policy_governance.py` | Validates policy version/hash transitions against a trusted approval manifest |
| Attribution | `scripts/cost_attribution.py` | Aggregates normalized costs by Environment, Owner and Project |
| Determinism | `scripts/deterministic_policy_check.py` | Repeats identical evaluations and compares output bytes/hashes |
| Acceptance | `scripts/phase6_acceptance.py` | Runs the integrated 14-scenario Phase 6 acceptance matrix |

## 5. Pull-request evaluation data flow

```mermaid
flowchart TD
    A[PR base SHA and head SHA] --> B[Separate base and head checkouts]
    B --> C[Terraform init and plan for each revision]
    C --> D[Terraform plan JSON]
    D --> E[Infracost CLI v2.23.0]
    E --> F[Raw Infracost JSON]
    F --> G[Schema validation and normalization]
    G --> H[Normalized USD monthly report]
    D --> I[Plan-to-estimate reconciliation]
    H --> I
    D --> J[Pricing metadata]
    H --> J
    J --> K[Pricing integrity validation]
    H --> L[Cost policy evaluation]
    I --> L
    K --> L
    M[Trusted policy and baseline from base revision] --> N[Policy and baseline governance]
    N --> L
    H --> O[Cost delta and attribution reports]
    L --> P[PASS / DENY / ERROR]
    O --> Q[PR comment and CI artifacts]
    P --> Q
    P --> R[Required status check]
```

### 5.1 Revision isolation

The PR workflow checks out the pull request base SHA into `base/` and the proposed head SHA into `head/`. Terraform plans and Infracost estimates are generated for both revisions to support cost comparison. The proposed revision is evaluated against the trusted policy/baseline material obtained from the base revision where required by governance.

The cost-evaluation job rejects fork pull requests, has `contents: read`, uses mock AWS credentials, disables EC2 metadata access, and does not persist checkout credentials. A separate PR-comment job receives `pull-requests: write` to publish the report. The cost-evaluation job receives the repository secret `INFRACOST_CLI_AUTHENTICATION_TOKEN` while executing same-repository PR-head code. Consequently, same-repository contributors who can modify that code are trusted with the token; fork rejection alone does not make arbitrary same-repository PR code safe. Restrict repository write access and review workflow/script changes. The token must never be committed or printed.

### 5.2 Terraform planning

Terraform initializes the example workload and creates a plan with refresh disabled, input disabled and state locking disabled. The plan is not applied. Terraform emits JSON for the cost estimator and reconciliation engine.

### 5.3 Estimation and normalization

Infracost CLI v2.23.0 scans the plan JSON. The report adapter validates the expected Infracost output contract and produces Cost Gate normalized report version 1.0.0. The normalized contract uses USD and a monthly period, and carries resource addresses/types, tags, base and usage costs, support status and summary totals.

Decimal arithmetic is used for monetary reconciliation and policy decisions. The sum of normalized resource costs must reconcile with the source summary. Nested component/subresource traversal must not double-count parent and child amounts.

### 5.4 Plan-to-cost reconciliation

Arithmetic reconciliation alone does not prove that every planned resource has been estimated. The separate reconciliation engine reads Terraform `planned_values`, recursively traverses child modules, excludes data sources, and matches exact resource addresses and types.

- Missing estimate for a planned managed resource: DENY.
- Unsupported estimate: DENY.
- Estimate with no planned resource: ERROR.
- Duplicate identity or resource-type mismatch: ERROR.
- Missing, invalid or ambiguous provider region: ERROR.
- Delete-only resources are excluded from the proposed inventory; replacements remain in scope.

The initial contract handles one plan and one normalized report. Ambiguous multi-provider/multi-region plans are rejected.

### 5.5 Pricing integrity

Pricing metadata records estimate-generation time, Infracost identity/version, Terraform plan metadata and the AWS region extracted from plan configuration. The pricing policy pins Infracost CLI v2.23.0, limits estimate age to 24 hours, and expects `us-east-1` for the current dev/staging/prod fixtures.

The estimate timestamp is not the AWS pricing-catalog update timestamp. The current Infracost JSON contract does not provide an authoritative catalog timestamp; catalog freshness is therefore marked `unverifiable` with a warning. It is not labelled fresh based on estimate-generation time.

### 5.6 Policy evaluation

The evaluator consumes the normalized proposed report, cost policy, environment, and separate uncertainty policy. It enforces:

- Environment monthly budget against the proposed environment total.
- Resource-type-specific cap where configured; otherwise the environment default resource cap.
- Required non-empty Environment, Owner and Project tags; Environment must match the evaluated environment.
- Usage-assumption exposure, calculated as aggregate usage-based monthly cost divided by total monthly cost.
- Supported currency, report contract, finite/non-negative bounded monetary values and consistent totals.

Budget and resource cap equality are permitted. A resource cap can deny a proposal even when its total is below the environment budget.

The usage-assumption ratio is an exposure measure, not a statistical confidence interval. Current maximum ratios are dev 25%, staging 20%, prod 10%. The policy is separately versioned to avoid changing the exact cost-policy bytes bound to baselines.

### 5.7 Outcomes and merge behavior

| Outcome | Meaning | Exit behavior / CI effect |
|---|---|---|
| PASS | Evaluation completed and all enforced controls passed | Evaluator success; required check can succeed |
| DENY | Valid evaluation identified a policy violation or prohibited incomplete pricing condition | Evaluator denial; required check fails |
| ERROR | Inputs or processing are malformed, inconsistent, ambiguous or insufficient to establish a trustworthy result | Evaluator error; required check fails |

The exact CLI exit-code contract is tool-specific. For example, cost policy uses PASS=0, DENY=1, ERROR=2; plan reconciliation uses PASS=0, DENY=1, ERROR=2. Workflows must treat non-zero outcomes as failure and must not publish a prior/stale PASS as the result of a failed evaluation.

## 6. Trusted baseline architecture

Baselines are separate snapshots for `dev`, `staging` and `prod` under `baselines/`. Each records schema version, environment, generation timestamp, source Git commit, cost-policy version and exact policy SHA-256, currency, monthly total, estimator metadata, and resource-level cost and attribution.

The baseline generator consumes a normalized report, not raw Infracost output. It rejects duplicate addresses, unsupported pricing, invalid costs, missing tags, mixed environments and summary/resource mismatches. Monetary values are canonical non-negative decimal strings. Output is written atomically.

PR evaluation may read baselines but must not mutate them. The trusted baseline update workflow is manually dispatched and verifies `refs/heads/main`. It delegates generation and validation to the reusable Infracost Inspection workflow and uploads proposed snapshots as an artifact. It does not push commits or bypass branch protection. An operator reviews the artifact and submits baseline changes through a normal PR.

Baseline integrity governance validates all three environments, exact policy bytes/hash, source-commit ancestry and monotonic generation timestamps. It rejects missing environment snapshots, unrelated/replayed source commits, future timestamps and timestamp rollback.

Baseline comparison is a separate signal from absolute budget enforcement. Baselines are estimates from synthetic fixtures, not actual deployed AWS spend.

See [Baseline Management](BASELINE_MANAGEMENT.md).

## 7. Policy governance architecture

The cost policy is `policies/cost-policy.json`. Its semantic version and SHA-256 over exact file bytes are recorded by evaluations and bound into baselines.

A changed cost policy must use a strictly higher SemVer version and an exact pre-approved old/new version-and-hash pair in `policies/approved-policy-transitions.json`. The governance workflow reads the approval manifest from the PR base revision, preventing a candidate policy from approving itself. Weakening changes require `weakening_approved: true` in the trusted record.

The approval manifest is merged through normal protected-main review before the policy-change PR. After the policy is merged, environment baselines must be regenerated against the new policy and proposed through a separate reviewed PR. The `approved_by` field is an auditable declaration, not a cryptographic identity assertion; GitHub review and commit history provide approval evidence.

The uncertainty and pricing-integrity policies are separately versioned contracts and are not silently treated as cost-policy upgrades.

See [Policy Versioning](POLICY_VERSIONING.md).

## 8. Attribution architecture

The attribution engine consumes the normalized report and required tag configuration. It produces independent groupings by Environment, Owner and Project, each with monthly USD cost and resource count, plus a sorted resource inventory. Every dimension must reconcile to the normalized report total using Decimal arithmetic. Missing or invalid required tags fail closed; costs are not silently placed into an unallocated bucket.

Attribution is read-only. It does not query AWS billing or mutate policy/baseline state.

See [Cost Attribution](COST_ATTRIBUTION.md).

## 9. Workflow topology and trust boundaries

| Workflow | Trigger / purpose | Trust boundary |
|---|---|---|
| `cost-gate-pr.yml` | PR cost estimate and enforcement | Same-repository PR only; read-only contents; Infracost secret; mock AWS credentials |
| `terraform-validation.yml` | Terraform fixture and Python regression validation | CI-only validation; no apply |
| `baseline-integrity.yml` | Validate baseline provenance/transitions on PRs | Read-only contents; compares base and candidate Git history |
| `baseline-update.yml` | Manual trusted baseline proposal | Requires main ref; read-only; serialized; artifact proposal only |
| `policy-governance.yml` | Validate policy approval transition | Uses approval manifest from trusted base revision |
| `deterministic-validation.yml` | Regression suite and five repeated evaluations | Read-only; uploads evidence artifact |
| `phase-6g-acceptance.yml` | Integrated 14-scenario acceptance; main-only Infracost integration | Read-only; mock AWS credentials; no apply; acceptance artifact |

Critical GitHub Actions dependencies are pinned to immutable commit SHAs in the workflows where implemented. Workflow-level permissions are set explicitly to `contents: read`; jobs further declare read-only permissions where applicable.

## 10. Security properties and residual boundaries

Implemented properties include fail-closed input validation, exact-byte policy/baseline binding, independent baseline and policy governance, least-privilege workflow permissions, no Terraform apply, and controlled artifacts.

These controls do not establish that Infracost estimates equal future bills, that usage assumptions match actual usage, or that all AWS services and charges are represented. GitHub repository administrators remain responsible for branch protection, required-check configuration, secret administration, reviewer access and repository settings. A compromised runner, GitHub account or upstream pricing source remains outside what application-level validation alone can prevent.

See [Threat Model](THREAT_MODEL.md) for threats, mitigations and residual risks, and [Operations](OPERATIONS.md) for response procedures.

## 11. Evidence and related documentation

- [Cost Policy](COST_POLICY.md)
- [Estimation Model](ESTIMATION_MODEL.md)
- [Baseline Management](BASELINE_MANAGEMENT.md)
- [Plan-to-Cost Reconciliation](PLAN_COST_RECONCILIATION.md)
- [Policy Versioning](POLICY_VERSIONING.md)
- [Cost Attribution](COST_ATTRIBUTION.md)
- [Adversarial Validation](ADVERSARIAL_VALIDATION.md)
- [Advanced Validation](ADVANCED_VALIDATION.md)
- [Deterministic Execution](DETERMINISTIC_EXECUTION.md)
- [Phase 4 Evidence](PHASE_4_EVIDENCE.md)
- [Phase 6G main-branch acceptance](https://github.com/DaunteW/cost-gate/actions/runs/51988970322)
