# Phase 6F — Deterministic Execution and Regression Protection

## Objective

Identical policy, estimate, uncertainty-policy, and environment inputs must produce byte-identical decision artifacts. The workflow proves this on GitHub-hosted runners and runs the complete regression suite before publishing evidence.

## Controls

- Python 3.12, Terraform 1.15.8, Infracost CLI v2.23.0, and the JSON Schema test dependency are explicitly versioned.
- The dedicated deterministic workflow pins its third-party GitHub Actions to immutable commit SHAs.
- The policy evaluator is executed five times against one normalized fixture. Each run must produce a valid terminal decision and an exit code consistent with PASS, DENY, or ERROR.
- The decision artifacts are compared byte-for-byte. The evidence records the common SHA-256 and decision status without embedding timestamps or run identifiers in the decision itself.
- The complete Python regression suite executes in the same workflow.
- Workflow permissions remain read-only; artifact upload is the only publication operation.

## Acceptance criteria

1. Five identical evaluations produce byte-identical JSON.
2. A changed decision artifact or inconsistent exit code fails the workflow.
3. Any Python regression test failure blocks deterministic acceptance.
4. The evidence artifact contains all five decisions and a machine-readable determinism summary.
5. The existing baseline, attribution, policy-governance, pricing-integrity, and Terraform reconciliation tests remain in the full suite.

## Scope note

This workflow proves deterministic output for the cost-policy evaluator using a stable normalized fixture. Pricing freshness remains time-dependent and is not asserted to be deterministic; its generated-at metadata is intentionally outside this decision-repeatability test. The PR workflow's operational estimate artifacts remain run-specific evidence and are not treated as canonical decision outputs.
