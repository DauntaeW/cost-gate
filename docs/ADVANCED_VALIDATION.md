# Phase 6G — End-to-End Acceptance

## Purpose

Final acceptance gate for Phase 6 advanced validation. It exercises policy evaluation, pricing integrity, policy governance, Terraform-to-Infracost reconciliation, malformed inputs, and deterministic evaluation in one reproducible GitHub Actions workflow.

## Execution model

- GitHub-hosted Ubuntu 24.04 runner; Python 3.12 and pinned dependencies.
- Complete Python regression suite.
- Terraform 1.15.8 fixture formatting, initialization, and validation.
- Existing reusable Infracost Inspection workflow on protected main.
- Machine-readable evidence retained as a 90-day Actions artifact.
- Read-only repository permissions and mock AWS credentials; no infrastructure deployment.

## Acceptance matrix

| Scenario | Expected result |
|---|---|
| Valid estimate, fresh metadata, approved policy | PASS |
| Usage-assumption uncertainty exceeds environment threshold | DENY |
| Unsupported pricing | DENY |
| Stale pricing metadata | DENY |
| Missing required pricing metadata contract | ERROR |
| Incorrect pricing region | DENY |
| Unapproved policy modification | DENY |
| Same policy version with changed content | DENY |
| Fully reconciled Terraform plan and estimate | PASS |
| Planned resource missing from estimate | DENY |
| Malformed monetary input | ERROR |
| Duplicate resource identity/address | ERROR |
| Inconsistent report and resource totals | ERROR |
| Five repeated identical evaluations | Byte-identical output |

The harness asserts each expected outcome. Unexpected statuses and exceptions cannot become successful zero-cost decisions.

## Evidence

The acceptance job writes artifacts/phase-6g/acceptance-matrix.json with source commit, expected and actual status per scenario, diagnostics, and aggregate pass/fail counts. The artifact is retained for 90 days. The reusable Infracost workflow independently generates real estimates and validates CLI output, plan scans, usage assumptions, normalized reports, attribution, and report contracts.

## Limitations

Infracost JSON does not expose an authoritative AWS pricing-catalog update timestamp. Existing policy records catalog freshness as unverifiable with a warning. Negative acceptance scenarios use controlled synthetic documents; the Infracost workflow separately exercises real CLI estimates. Terraform validation uses mock credentials and does not run terraform apply or create billable AWS resources.

## Completion criteria

1. Every acceptance matrix scenario passes.
2. Complete Python regression suite passes.
3. Terraform fixtures validate.
4. Infracost integration succeeds on protected main.
5. Main-branch evidence artifact is present and reviewed.
