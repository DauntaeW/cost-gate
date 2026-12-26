# Cost Gate Threat Model

## 1. Purpose

This threat model identifies security and integrity risks in Cost Gate's Terraform pull-request cost evaluation, trusted baseline process, policy governance and CI evidence handling. It documents implemented mitigations and residual risks; it does not claim that a CI cost estimate is equivalent to actual AWS billing or that the system is immune to compromised source control or CI infrastructure.

## 2. System and security objectives

**Assets**
- Trusted cost policy and its exact-byte SHA-256 identity.
- Approved policy-transition manifest.
- Environment baseline snapshots and provenance.
- Terraform plan JSON, raw and normalized cost reports.
- Pricing metadata and reconciliation results.
- Infracost authentication token.
- GitHub workflow definitions, required status checks and CI artifacts.
- Cost decisions and their associated evidence.

**Security objectives**
1. A proposed change must not approve itself by modifying the policy or baseline used to judge it.
2. Missing, unsupported, malformed or inconsistent cost inputs must not become a zero-cost PASS.
3. A cost estimate must correspond to the proposed managed Terraform resource inventory.
4. Baseline changes must be traceable to reviewed source history and the policy bytes that generated them.
5. CI credentials and permissions must be limited to the work being performed.
6. Reports and decisions must be reproducible and explainable.

## 3. Trust boundaries

```mermaid
flowchart TB
    subgraph Untrusted["Untrusted proposal boundary"]
      PR[PR branch: Terraform, policies, scripts, workflow changes]
      Plan[Proposed Terraform plan JSON]
      Raw[Raw Infracost estimate]
    end
    subgraph CI["GitHub-hosted CI boundary"]
      Runner[Ephemeral GitHub Actions runner]
      Validate[Schema, normalization, pricing and plan reconciliation]
      Eval[Policy evaluator]
      Artifact[Run-scoped artifacts and PR report]
    end
    subgraph Trusted["Protected-main trust boundary"]
      Main[Protected main revision]
      Policy[Trusted policy and approval manifest]
      Baseline[Trusted dev / staging / prod baselines]
      Update[Manually dispatched baseline proposal workflow]
    end
    PR --> Runner
    Runner --> Plan
    Plan --> Raw
    Raw --> Validate
    Plan --> Validate
    Main --> Policy
    Main --> Baseline
    Policy --> Eval
    Baseline --> Eval
    Validate --> Eval
    Eval --> Artifact
    Update --> Baseline
```

The diagram is logical: PR workflow code and proposed Terraform are candidate inputs, while approval records and baseline trust are anchored to the PR base/protected-main revision. GitHub-hosted runners and GitHub's control plane are trusted infrastructure dependencies.

## 4. Threat analysis

| ID | Threat / abuse case | Impact | Implemented controls | Residual risk |
|---|---|---|---|---|
| T-01 | Malicious Terraform change introduces expensive or unexpected resources | Unreviewed spend after deployment | Plan-only evaluation; Infracost estimate; environment budget and per-resource caps; required PR checks; plan-to-estimate reconciliation | Estimates can omit unmodeled services/usage; enforcement depends on required checks being configured and branch protection not bypassed |
| T-02 | Cost report is malformed, manipulated or internally inconsistent | Understated or misleading cost decision | Infracost output contract validation; strict normalized report validation; exact key/type checks; Decimal arithmetic; resource and summary reconciliation; adversarial tests | A compromised estimator, runner or trusted code revision can still generate misleading but structurally valid input |
| T-03 | Planned resource is absent from estimate, or unsupported resource is treated as zero | Incomplete cost coverage | Exact address/type matching against Terraform planned_values; duplicate detection; unsupported-pricing DENY; estimate-only resources ERROR | Reconciliation supports the current one-plan/one-report and explicit constant-region contract; unsupported resources require remediation or future explicit exception design |
| T-04 | PR changes or replays trusted baseline data | Baseline drift, rollback or manipulated comparison | Base/head separation; PR workflow read-only; baseline schema and exact policy hash validation; Git ancestry and monotonic timestamp governance; all three environments required | GitHub administrators or maintainers with sufficient permissions can alter protected-branch settings or merge malicious changes |
| T-05 | Attacker weakens cost policy or changes content without version increment | Excessive spend allowed by relaxed controls | SemVer enforcement; exact-byte SHA-256; approval manifest from trusted base; exact old/new hash pair; weakening classification and explicit approval; baseline refresh after policy merge | Approval-manifest merge and GitHub review are the trust boundary; `approved_by` is not a cryptographic identity proof; future policy fields must be added to weakening detection |
| T-06 | Third-party GitHub Action is compromised or mutable tag changes | Runner compromise, secret exposure or artifact tampering | Critical actions pinned to immutable commit SHAs where implemented; explicit workflow permissions; version-pinned Terraform/Python/Infracost; limited secret exposure | Pinning does not eliminate vulnerabilities in the pinned revision, transitive dependencies, runner image, installer downloads or upstream tool binaries |
| T-07 | Workflow receives excessive GitHub permissions or untrusted code receives secrets | Repository modification or secret exfiltration | Cost-evaluation job has `contents: read`; fork PRs are rejected before estimation; checkout credentials are not persisted; PR-comment job receives only `pull-requests: write`; baseline refresh is read-only; no AWS deployment credentials | The cost-evaluation job receives `INFRACOST_CLI_AUTHENTICATION_TOKEN` while executing code from the same-repository PR head. Therefore, repository write access and the ability to create/update same-repository branches are inside the secret trust boundary: a malicious or compromised contributor could alter scripts/workflow steps to exfiltrate the token. Fork rejection does not protect against malicious same-repository branches. Restrict repository write access, review workflow/script changes, consider environment approval or a separate trusted estimation job, and rotate the token if exposure is suspected |
| T-08 | Estimate is stale, wrong-region or uses unexpected estimator version | Invalid price basis | Infracost CLI v2.23.0 pin; 24-hour estimate-age limit; expected region policy; metadata validation | Current Infracost output does not expose authoritative catalog-update time; catalog freshness remains unverifiable |
| T-09 | Usage assumptions are omitted or materially wrong | Underestimated variable costs | Version-controlled `infracost-usage.yml`; documented synthetic quantities; HCL/plan JSON consistency checks; usage-cost exposure thresholds | Assumptions are estimates, not telemetry; omitted dimensions and real consumption variance cannot be inferred by the gate |
| T-10 | Sensitive plan data, tokens or internal details leak through logs/artifacts | Credential or infrastructure information disclosure | Mock AWS credentials; EC2 metadata disabled; secret stored in GitHub Actions secret; artifacts scoped to workflow runs with configured retention; no apply | Terraform plan JSON and artifacts may contain sensitive configuration values; access and retention settings must be reviewed; never upload secrets or unnecessary plan data |
| T-11 | Failed evaluation leaves or publishes a stale PASS | Unsafe merge decision | Distinct PASS/DENY/ERROR contracts; non-zero failure behavior; machine-readable outputs; required checks; deterministic and end-to-end regression tests | GitHub branch-protection configuration must require the correct current check contexts; maintainers must not treat a prior run as evidence for a new commit |
| T-12 | Concurrent or replayed baseline update creates rollback or conflicting snapshots | Loss of baseline integrity | Manual main-only workflow; non-cancelling concurrency group; artifact proposal rather than direct push; Git ancestry and monotonic timestamps | Operator can submit an incorrect proposal; correctness depends on review and required checks |

## 5. Key trust decisions

### 5.1 Proposed code is not the approval authority

The cost workflow checks out the PR base and proposed revisions separately. Policy transition approval is loaded from the base revision, not the candidate branch. Baseline integrity checks compare the base and candidate snapshots against their respective policy bytes and Git histories. A PR cannot legitimize its own policy change simply by adding an approval record to the same candidate branch.

### 5.2 Unknown cost is not zero cost

The system separates policy denial from evaluation error. Unsupported resources are explicitly denied by reconciliation. Missing estimates, malformed amounts, invalid currency, inconsistent totals, duplicate addresses and ambiguous region data produce DENY or ERROR according to the control contract. Neither outcome is a successful zero-cost PASS.

### 5.3 Baseline proposal is not baseline mutation

The baseline refresh workflow runs only from `refs/heads/main`, is serialized and read-only. It generates and validates proposed snapshots as an artifact. A maintainer must review and submit those files through an ordinary pull request; no workflow writes directly to protected main.

### 5.4 Estimate freshness is not catalog freshness

The 24-hour limit applies to the generation time of the estimate. It does not prove when AWS last updated its price catalog. Because the current Infracost JSON contract does not provide an authoritative catalog timestamp, Cost Gate reports catalog freshness as unverifiable.

## 6. Security assumptions

The design assumes:
- GitHub's control plane, hosted runner isolation and repository authentication behave as intended.
- Protected-branch rules require the intended Cost Gate checks and restrict bypass privileges.
- Maintainers review policy, baseline, workflow and dependency changes.
- The Infracost CLI and its pricing source are not compromised.
- GitHub Actions secrets are configured with appropriate access and are not exposed to untrusted jobs.
- The default branch is the trusted source for policy approval records and baseline history.

## 7. Residual risks and limitations

- **Estimate fidelity:** Infracost estimates are not actual bills. Actual spend may differ because of usage, utilization, discounts, data transfer, pricing changes and services outside the scanned Terraform inventory.
- **Catalog provenance:** authoritative pricing-catalog freshness cannot currently be verified from the Infracost JSON contract.
- **Usage assumptions:** thresholds measure the share of estimate represented by configured usage costs; they do not measure the accuracy of those assumptions or all uncertainty.
- **Supply chain:** immutable action SHAs reduce tag-movement risk but do not prove the pinned code or its dependencies are safe.
- **Repository administration:** a privileged administrator can change rulesets, secrets, workflows or merge permissions.
- **Plan sensitivity:** plan JSON and diagnostic artifacts may contain sensitive values; artifact retention and access must be governed.
- **Scope:** the current reconciler rejects ambiguous multi-provider/multi-region plans and dynamically derived provider regions rather than guessing.
- **Policy classifier coverage:** weakening detection covers the current cost-policy fields; new policy fields require corresponding classifier logic and tests.

## 8. Explicitly out of scope

Cost Gate does not currently provide:
- AWS account billing ingestion, Cost Explorer integration or actual-spend reconciliation.
- Runtime budgets, anomaly detection or automated resource shutdown.
- Terraform apply, deployment authorization or cloud-account mutation.
- Complete coverage of every AWS service, pricing dimension or third-party service.
- Cryptographic attestation of human approver identity.
- A guarantee that every third-party action, runner component or upstream pricing source is free of vulnerabilities.

## 9. Security review checklist

Before adopting or materially changing the system, verify:
- [ ] Required PR checks are enforced by the protected-main ruleset.
- [ ] Only intended maintainers can bypass protection or change repository settings.
- [ ] `INFRACOST_CLI_AUTHENTICATION_TOKEN` is a repository secret with appropriate access.
- [ ] No AWS deployment credentials are configured for these validation workflows.
- [ ] Fork PRs cannot access privileged secrets.
- [ ] Workflow permissions remain least-privilege.
- [ ] Third-party actions remain pinned to reviewed immutable SHAs.
- [ ] Baseline updates remain main-only, serialized and artifact-only.
- [ ] Policy approval records originate from trusted base history.
- [ ] Plan/report artifacts do not contain unnecessary secrets or sensitive values.
- [ ] Retention and access controls for GitHub Actions artifacts remain appropriate.
- [ ] New policy fields are covered by weakening-detection tests.

## 10. Related documents

- [Architecture](ARCHITECTURE.md)
- [Operations](OPERATIONS.md)
- [Cost Policy](COST_POLICY.md)
- [Baseline Management](BASELINE_MANAGEMENT.md)
- [Policy Versioning](POLICY_VERSIONING.md)
- [Estimation Model](ESTIMATION_MODEL.md)
- [Plan-to-Cost Reconciliation](PLAN_COST_RECONCILIATION.md)
- [Deterministic Execution](DETERMINISTIC_EXECUTION.md)
