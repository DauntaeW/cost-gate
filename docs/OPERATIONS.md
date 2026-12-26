# Cost Gate Operations

## 1. Purpose

This runbook describes how to operate, troubleshoot and safely change Cost Gate. It is intended for engineers reviewing pull-request cost decisions and maintainers responsible for policy, baseline and CI workflow changes.

Cost Gate is a plan-and-estimate control. It does not deploy infrastructure or replace AWS billing systems.

## 2. Operational principles

1. Treat **PASS**, **DENY** and **ERROR** as different outcomes.
2. Do not override an ERROR by assuming the cost is zero.
3. Inspect the exact workflow run and commit SHA associated with the PR.
4. Do not use a stale artifact or prior successful run to justify a new commit.
5. Change trusted policy and baselines through reviewed pull requests.
6. Keep Terraform, Infracost and Python validation in GitHub Actions; do not apply infrastructure as part of troubleshooting.

## 3. First-response workflow

For any failed Cost Gate check:

1. Open the PR's **Checks** tab.
2. Identify the failed required check and open its exact run.
3. Confirm the run's event, branch, head SHA and PR number match the change being reviewed.
4. Open the failed job and identify the first failing step; later failures may be consequences.
5. Download the run-scoped JSON artifact when one exists. Check its status, error/violation details, source commit and policy version/hash.
6. Classify the failure as DENY (a policy control was violated) or ERROR (the system could not establish a trustworthy evaluation).
7. Correct the input, policy or workflow defect on the PR branch, push a new commit and wait for fresh required checks.

Do not merge while a required check is failing, pending, missing or associated with an earlier head SHA.

## 4. Runbook: cost evaluation returns DENY

**Meaning:** the evaluator completed and identified a policy violation or prohibited pricing condition.

### Procedure

1. Read the PR cost comment and machine-readable policy result.
2. Record the environment, policy ID, resource address (if supplied), observed amount and configured limit.
3. Determine which control fired:
   - Environment monthly budget: compare proposed total against the environment budget.
   - Resource cap: compare the affected resource against its type-specific cap or environment default cap.
   - Attribution: inspect required Environment, Owner and Project tags; Environment must match the evaluation environment.
   - Usage-assumption exposure: inspect aggregate usage cost, total estimate, measured ratio and environment threshold.
   - Unsupported pricing or missing estimate: treat as an incomplete cost view; do not assume zero.
4. Verify that the Terraform change and estimate represent the intended architecture and usage assumptions.
5. Remediate the proposed infrastructure or correct the documented usage assumptions. If a policy change is genuinely required, use the governed policy-change procedure in Section 7.
6. Push the correction and inspect the new run for the new head SHA.

### Do not

- Increase a budget or resource cap merely to make a PR pass without an approved policy change.
- Remove required tags to bypass attribution.
- Add a fake usage quantity or unsupported-resource cost to manufacture a passing result.
- Treat baseline comparison as a substitute for absolute budget enforcement.

## 5. Runbook: evaluation returns ERROR

**Meaning:** the evaluator could not establish a reliable result. This is not a policy approval or a zero-cost result.

### Common causes and response

| Symptom | Likely cause | Response |
|---|---|---|
| Invalid JSON / schema error | Malformed raw or normalized report, plan or policy | Identify the producer step; validate the contract and fixture; correct the producer or input |
| Missing/invalid monetary value | Null, string in wrong format, negative, NaN, infinity or out-of-range amount | Correct the source data; never substitute zero |
| Resource/summary mismatch | Normalization or report corruption/double counting | Inspect raw Infracost output and normalized resource totals; correct adapter or fixture |
| Duplicate resource address | Duplicate Terraform inventory or estimate identity | Identify the duplicate source; do not choose one record arbitrarily |
| Unexpected report fields / wrong currency | Contract drift or incompatible producer version | Review schema and tool-version change; update contract/tests deliberately |
| Missing/ambiguous AWS region | Dynamic or multiple provider region configuration | Use an explicit constant provider region supported by the current contract, or design a reviewed extension |
| Policy version/hash mismatch | Policy content changed without valid version/approval/baseline transition | Follow policy governance; do not edit the baseline hash by hand |
| Baseline provenance failure | Source commit is unrelated, replayed, future-dated or timestamp regressed | Reconstruct from trusted main history and regenerate via the trusted baseline process |

### Procedure

1. Preserve the failed run URL and commit SHA.
2. Read the machine-readable ERROR object and identify the failing validator.
3. Determine whether the defect is in Terraform plan data, Infracost output, normalized report, pricing metadata, policy, baseline or workflow.
4. Correct the underlying producer or input on a branch.
5. Add or update a regression fixture/test for the failure if the defect exposes a missing validation case.
6. Push and wait for the full required checks. Confirm the new run completes and the result is not merely a skipped step.

## 6. Runbook: unsupported resource or missing estimate

The plan-to-cost reconciler compares managed resources in Terraform `planned_values` with normalized Infracost resources.

### Procedure

1. Open the reconciliation JSON artifact and identify the resource address, Terraform type and reason.
2. Confirm whether the resource is a managed resource in the proposed plan; data sources are excluded.
3. If the estimate is missing, confirm the resource is represented in the Infracost input and inspect the raw Infracost output.
4. If Infracost marks the resource unsupported, do not assign a zero amount or remove it from the plan inventory to satisfy the gate.
5. Choose a legitimate remediation: redesign/use a supported representation, remove the resource if not required, or develop a separately reviewed exception contract with explicit pricing source, owner, evidence and tests. The current implementation does not provide a general unsupported-resource waiver.
6. Re-run the PR workflow and verify the reconciliation result reports complete coverage.

Estimate-only resources, duplicate addresses and type mismatches are ERROR conditions and require investigation of plan/report identity, not manual acceptance.

## 7. Runbook: cost policy change and approval

The cost policy is `policies/cost-policy.json`. Its exact file bytes are SHA-256-bound to environment baselines.

### Required sequence

1. Define the business reason and exact intended control change.
2. Update the candidate policy and increment `policy_version` using a strictly higher semantic version.
3. Calculate the SHA-256 of the exact candidate file bytes; do not hash a reformatted or parsed representation.
4. Review whether the change weakens a control. Weakening includes raising budgets/caps, removing required tags, expanding allowed environments or disabling estimation requirements.
5. Create an approval-manifest-only PR adding an exact old/new version and hash transition to `policies/approved-policy-transitions.json`. Include approval ID, approver declaration, timestamp, change summary and `weakening_approved`.
6. Merge the approval-manifest PR through protected-main review. The trusted base manifest is the approval source; the policy candidate cannot approve itself.
7. Submit a separate policy-change PR. Governance must validate the exact version/hash pair and weakening flag against the manifest on its base revision.
8. After policy merge, regenerate all three environment baselines against the new policy using the trusted baseline update workflow.
9. Submit the proposed baseline files through a separate normal PR and pass baseline integrity checks.

Do not change the policy and approval manifest together as a self-approving change. Do not edit baseline policy hashes manually.

See [Policy Versioning](POLICY_VERSIONING.md).

## 8. Runbook: trusted baseline refresh

### Generate proposal

1. Confirm the current default branch is healthy and contains the intended policy.
2. In GitHub Actions, select **Trusted Baseline Update**.
3. Dispatch it from `main` only. The workflow rejects any ref other than `refs/heads/main`.
4. Wait for the reusable Infracost Inspection workflow to complete.
5. Download the generated dev, staging and prod baseline artifact.
6. Review the source commit, environment, generated timestamp, estimator metadata, policy version/hash, resource inventory, attribution and monthly totals.
7. Compare the proposal to the existing snapshots and explain material changes.
8. Submit the proposed baseline files in a PR. Do not push directly to main.
9. Confirm baseline integrity governance passes for all three environments and the full required PR checks pass.

### Integrity failure

If provenance fails, do not edit source commits or timestamps to make the file pass. Check whether:
- the previous baseline source is an ancestor of the PR base;
- the candidate source is an ancestor of the PR head and descends from the previous baseline source;
- the generation timestamp is timezone-aware, not in the future, and strictly later for a changed snapshot;
- all three environment snapshots are present;
- the policy version and exact-byte hash match the candidate policy.

If any condition is false, regenerate from the correct trusted main revision and submit a new proposal.

See [Baseline Management](BASELINE_MANAGEMENT.md).

## 9. Runbook: stale or unverifiable pricing metadata

The pricing-integrity policy currently pins Infracost CLI v2.23.0, enforces a maximum estimate age of 24 hours and expects `us-east-1` for the configured environments.

### Stale estimate

1. Inspect the pricing metadata artifact for estimate timestamp and estimator version.
2. Confirm the timestamp is timezone-aware and within the policy age limit.
3. Regenerate the estimate through the current workflow; do not edit the timestamp in an artifact.
4. If the run is unexpectedly old, inspect runner queue delays and the workflow that generated the metadata.

### Wrong region or estimator

1. Compare the region in Terraform plan configuration with pricing metadata and the environment's expected region.
2. Check that the workflow used the pinned Infracost version.
3. Correct the provider configuration or approved pricing policy through review; do not rewrite metadata to conceal a mismatch.

### Catalog freshness

The current Infracost JSON contract does not expose an authoritative pricing-catalog update timestamp. The system reports catalog freshness as `unverifiable` with a warning. This is a known limitation, not a transient validation failure. Do not describe estimate age as proof of catalog freshness.

## 10. Runbook: attribution failure

Required tags are Environment, Owner and Project. Environment must be one of the policy-approved values and match the environment being evaluated.

1. Open the attribution report or policy violation.
2. Identify the resource address and missing/empty/invalid tag.
3. Correct the Terraform resource/module tag source and confirm propagation to the planned resource.
4. Confirm Environment uses the exact allowed value (`dev`, `staging` or `prod`) and matches the selected evaluation environment.
5. Re-run the PR workflow.
6. Confirm each Environment, Owner and Project dimension reconciles to the normalized report total.

Do not assign untagged costs to an arbitrary catch-all owner; the current contract fails closed.

## 11. Runbook: failed GitHub Actions workflow

1. Confirm the workflow run's commit SHA, branch, event and PR number.
2. Open the first failing job step and capture its error message.
3. Check for missing `INFRACOST_CLI_AUTHENTICATION_TOKEN` only in the repository's Actions secret configuration; never print the value. The cost-evaluation job exposes this token while running same-repository PR-head code, so only trusted repository contributors should be able to create or update branches that trigger this workflow. Review all changes to scripts and workflow files before allowing the job to run. Fork PRs are rejected, but that does not mitigate malicious same-repository branch content.
4. For Terraform initialization failures, inspect provider lock files, provider cache behavior and the exact Terraform version in the workflow.
5. For Infracost failures, inspect CLI installation/version and authentication errors without exposing the token.
6. For Python failures, inspect the exception and the test/regression output. Run authoritative Python tests in GitHub Actions, not by treating a local run as CI evidence.
7. For artifact upload failures, check the expected output path and the artifact step's `if-no-files-found` behavior.
8. Correct the cause on a branch and push. Re-run the relevant workflow and all required PR checks.
9. If a workflow definition or action pin changed, review its permissions, trigger conditions, secrets exposure and immutable action SHA.

Do not rerun a failed workflow indefinitely without understanding whether the failure is transient or deterministic.

## 12. Runbook: deterministic evaluation failure

The deterministic workflow evaluates the same normalized fixture five times and compares output bytes and SHA-256 values.

1. Open the deterministic execution artifact.
2. Compare each repetition's status, exit code, output size and SHA-256.
3. If hashes differ, identify volatile fields, ordering differences, timestamp injection or non-canonical numeric formatting.
4. Fix serialization or evaluation behavior; do not weaken the byte-identical requirement.
5. Add a regression test and run the complete CI suite.
6. Verify a fresh main-branch run produces five matching outputs.

## 13. Evidence and artifact handling

Use the workflow run as the durable pointer to an execution. Artifacts are run-scoped and expire according to configured retention; the Phase 6G acceptance artifact was configured for 90 days, while deterministic evidence is configured for 30 days and several other workflow artifacts use shorter retention.

When recording evidence, preserve:
- workflow name and run URL;
- event, branch and source commit SHA;
- job conclusion and relevant step results;
- artifact name/ID and retention period, when available;
- machine-readable status and scenario results;
- policy version/hash and environment where applicable.

Do not assume a previously downloaded artifact remains available. Do not commit raw plan JSON or reports containing sensitive values merely to make evidence permanent. Prefer sanitized summaries and links to run history.

Verified main-branch references at Phase 6 completion:
- [Phase 6G end-to-end acceptance](https://github.com/DaunteW/cost-gate/actions/runs/51988970322) — 14 of 14 scenarios passed.
- [Terraform fixture validation](https://github.com/DaunteW/cost-gate/actions/runs/51988970194) — successful.
- [Deterministic policy validation](https://github.com/DaunteW/cost-gate/actions/runs/51988970314) — successful.

## 14. Escalation and change control

Escalate to the repository maintainers when:
- a required check is missing or branch protection appears bypassable;
- a policy weakening is requested;
- baseline provenance cannot be reconstructed from Git history;
- an unsupported resource is business-critical and needs a formal exception design;
- a workflow requires additional permissions or secrets;
- a suspected secret or sensitive plan value has been exposed.

For suspected token exposure, rotate/revoke the GitHub secret through repository settings, review workflow logs and artifacts, and investigate access before re-enabling the workflow. Do not paste the token into an issue or chat.

## 15. Related documents

- [Architecture](ARCHITECTURE.md)
- [Threat Model](THREAT_MODEL.md)
- [Cost Policy](COST_POLICY.md)
- [Estimation Model](ESTIMATION_MODEL.md)
- [Baseline Management](BASELINE_MANAGEMENT.md)
- [Policy Versioning](POLICY_VERSIONING.md)
- [Plan-to-Cost Reconciliation](PLAN_COST_RECONCILIATION.md)
- [Cost Attribution](COST_ATTRIBUTION.md)
- [Deterministic Execution](DETERMINISTIC_EXECUTION.md)
