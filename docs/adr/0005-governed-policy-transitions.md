# ADR 0005: Govern Policy Changes Through Versioned, Approved Transitions

- **Status:** Accepted
- **Decision date:** 2026-12-26
- **Scope:** Cost policy integrity and change authorization

## Context

A policy engine is only as trustworthy as the policy it evaluates. A pull request that relaxes budgets, removes required tags or disables controls must not be able to approve itself by changing both the policy and its claimed approval record. Reusing a version number for changed policy content also makes audit history ambiguous.

Cost Gate needs to bind policy identity to exact file content and establish approval through trusted repository history.

## Decision

Use semantic versioning for the cost policy and calculate SHA-256 over the exact policy file bytes. Require policy changes to increment the version and match an exact old/new version-and-hash pair in `policies/approved-policy-transitions.json`.

The governance validator reads the approved transition manifest from the PR base revision. A candidate branch cannot authorize its own transition. Weakening changes require an explicit `weakening_approved: true` declaration in the trusted approval record. Same-version content changes, version downgrades and unapproved transitions are rejected.

After an approved policy change is merged, regenerate environment baselines against the new policy and submit those baselines through a separate reviewed PR.

## Alternatives considered

1. **Trust the policy version field alone.** Rejected because content can change without changing the version.
2. **Hash parsed/canonical JSON only.** Rejected because the governance contract intentionally binds the exact committed file bytes, including formatting and byte-level changes.
3. **Allow candidate policy and approval manifest to change together.** Rejected because this would allow self-approval from untrusted proposed content.
4. **Require a manual reviewer comment only.** Not selected as the machine-verifiable transition contract; GitHub review remains important, but the exact approved content pair must also be validated by CI.
5. **Automatically approve any higher version.** Rejected because version increment alone does not establish authorization, especially for weakening changes.

## Consequences

### Positive

- Policy identity is exact and independently verifiable.
- Version reuse, downgrade and unapproved content changes are rejected.
- Approval is anchored to trusted base-branch history.
- Baseline/policy consistency is testable.

### Trade-offs and residual limitations

- Approval-manifest maintenance adds a deliberate two-step policy-change workflow.
- The `approved_by` field is an auditable declaration, not cryptographic proof of a human identity.
- Weakening detection is code-defined and must be updated and tested when policy fields are added.
- GitHub branch protection, reviewer authorization and administrator controls remain part of the trust model.

## Implementation references

- `scripts/policy_governance.py`
- `policies/approved-policy-transitions.json`
- `policies/approved-policy-transitions.schema.json`
- `.github/workflows/policy-governance.yml`
- `docs/POLICY_VERSIONING.md`
