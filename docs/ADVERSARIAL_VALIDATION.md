# Phase 6E — Adversarial Validation

## Objective

Ensure malformed, inconsistent, unexpectedly shaped, or manipulated cost evidence cannot produce a successful evaluation. Invalid evidence is an error; valid evidence that violates an explicit cost policy is a denial. Neither condition is represented as a zero-cost pass.

## Enforced input boundaries

### Monetary values

- Costs must be finite, non-negative decimal values.
- Boolean values are not monetary values.
- NaN, positive/negative infinity, malformed numeric strings, and negative values are rejected.
- Monthly monetary inputs are bounded at USD 1,000,000,000,000 to prevent unbounded values and arithmetic abuse.
- Policy transition review and Infracost normalization apply the same upper bound.

### Policy and report contracts

- Policy versions use canonical three-part semantic versions (no leading zeroes in numeric components).
- Normalized reports, summaries, resources, and cost components reject missing or unexpected fields.
- Currency remains USD and report version remains explicitly supported.
- Resource IDs and resource addresses must be unique.
- Tag keys must be non-empty strings; tag values must be strings. Required-tag and environment-tag policy violations remain explicit DENY outcomes.
- Cost components must reconcile internally and aggregate exactly to their parent resource's base, usage, and monthly costs.
- Resource totals, declared summary totals, resource counts, and costed-resource counts must reconcile.

### Terraform plan and pricing metadata

- Terraform plan resource inventory, resource changes, and provider configuration must be present and correctly typed.
- Missing resource arrays, malformed plan structures, duplicate change addresses, invalid regions, and ambiguous regions are errors.
- Pricing metadata rejects unexpected fields, malformed regions, invalid age limits, stale estimates, and inconsistent provenance.
- Policy transition checks reject noncanonical versions, invalid transition hashes, and excessive monetary values.

## Outcome semantics

| Outcome | Meaning | CI exit |
|---|---|---:|
| PASS | Input is valid and all applicable controls are satisfied | 0 |
| DENY | Input is valid but violates a policy control | 1 |
| ERROR | Input is malformed, incomplete, inconsistent, or cannot be trusted | 2 |

An ERROR must never be converted into an empty report, a default zero, or PASS. Unsupported pricing remains fail-closed.

## Adversarial regression coverage

The Phase 6E test suite includes negative, infinite, NaN, and excessively large amounts; duplicate IDs and addresses; malformed and unexpected tags; noncanonical policy versions; malformed transition hashes; unexpected report and metadata fields; inconsistent resource/component/summary totals; malformed or incomplete Terraform plan data; duplicate plan changes; and malformed/unexpected AWS regions.

Existing valid fixtures and prior phase regression tests remain part of the same GitHub Actions Python test run.

## Execution

All tests execute in the GitHub Actions workflow **Terraform Fixture Validation** on GitHub-hosted runners. Do not run Terraform, Infracost, or Python tests locally as part of this project workflow.

## Acceptance criteria

- Adversarial inputs are rejected with actionable diagnostics.
- Invalid inputs never produce PASS.
- Policy violations remain DENY; malformed evidence remains ERROR.
- Existing valid fixtures continue to pass.
- The complete existing Python test suite and Terraform fixture validation pass in CI.
