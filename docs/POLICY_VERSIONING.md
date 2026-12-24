# Policy Versioning and Drift Governance

## Contract

Every cost-policy evaluation is tied to the exact UTF-8 file bytes of `policies/cost-policy.json`. The evaluator records the semantic version and SHA-256 digest. Baselines continue to bind to the exact policy version and digest that created them.

## Approval model

Policy transitions are approved in two protected-main changes:

1. Prepare the candidate policy and calculate its exact SHA-256. Determine whether the change weakens any control.
2. Submit an approval-manifest-only pull request adding an exact transition record to `policies/approved-policy-transitions.json`. This record must identify the old/new versions and hashes, approval ID, approver, timestamp, change summary, and whether weakening is explicitly approved. Merge it through normal protected-main review.
3. Submit the policy-change pull request. The governance workflow reads the approval manifest from the PR base revision—not from the candidate branch—and verifies the exact transition. The candidate cannot approve itself.
4. After policy merge, regenerate all environment baselines against the new policy through the trusted baseline update process and submit the snapshots through the normal review workflow.

The protected-main merge of the approval-manifest change is the approval boundary. The `approved_by` field is an auditable declaration, not a cryptographic identity assertion; GitHub review and commit history provide the actual approval evidence.

## Enforcement

- Unchanged exact bytes and version: PASS.
- Content change requires a strictly greater SemVer version.
- Same version with different bytes: DENY.
- Lower version: DENY.
- Any changed policy requires an exact pre-approved old/new version and SHA-256 pair.
- Increases to budgets or resource caps, removal of required tags, expansion of allowed environments, or disabling existing estimation requirements are classified as weakening.
- Weakening requires `weakening_approved: true` in the trusted approval record.
- Candidate policy must remain bound to the trusted baseline policy on the PR base revision. A policy upgrade therefore also requires a separately reviewed baseline refresh after the policy itself is merged.

## Scope

This transition contract governs `cost-policy.json`. The uncertainty and pricing-integrity contracts remain independently versioned and continue to be validated by their existing evaluators. Changes to those contracts are not silently treated as cost-policy upgrades.

## CLI

```bash
python scripts/policy_governance.py \
  --base-policy base/policies/cost-policy.json \
  --candidate-policy head/policies/cost-policy.json \
  --approved-transitions base/policies/approved-policy-transitions.json \
  --trusted-baseline base/baselines/dev.json \
  --output artifacts/policy-governance/result.json
```

Exit codes: 0 PASS, 1 DENY. Invalid or missing inputs are fail-closed DENY outcomes.

## Limitations

Weakening detection explicitly covers the current cost-policy contract: environment scope, monthly budgets, default and resource-type caps, required attribution tags, allowed environment values, and estimation booleans. A future policy-contract field must be added to this classifier and its tests before it can be relied upon for transition governance.
