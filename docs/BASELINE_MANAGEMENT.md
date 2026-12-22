# Baseline Management

## 1. Purpose

Cost Gate maintains trusted monthly cost snapshots for dev, staging, and prod.

Baselines provide a reference point for evaluating proposed infrastructure changes and tracking environment cost over time.

## 2. Baseline Format

Each baseline uses the normalized contract defined in:

`baselines/baseline.schema.json`

A baseline records:

- Schema version.
- Environment.
- Generation timestamp in UTC.
- Source Git commit SHA.
- Cost policy version.
- SHA-256 hash of the exact cost policy file.
- Currency and monthly total.
- Infracost CLI name and version.
- Individual resource addresses, types, monthly costs, and attribution tags.

Raw Infracost output is not the trusted baseline format.

### Monetary Representation

All monetary values use canonical, non-negative decimal strings.

Examples:

- `"0"`
- `"20"`
- `"20.123456789"`

Numeric JSON values and scientific notation are not accepted.

This preserves decimal precision and avoids binary floating-point
representation errors.

### Validation Responsibilities

JSON Schema validates the structural contract, required fields,
data types, supported environments, and field formats.

Semantic validation is responsible for:

- Unique Terraform resource addresses.
- Reconciliation of resource costs against the recorded total.
- Environment tag consistency.
- Monetary precision and arithmetic consistency.
- Baseline metadata integrity.

## 3. Environment Isolation

Each environment has an independent baseline:

- `baselines/dev.json`
- `baselines/staging.json`
- `baselines/prod.json`

An evaluation must use the baseline matching its target environment.

A baseline from one environment must never be used as a substitute for another.

## 4. Pull Request Access

Pull request evaluations:

- Read the existing baseline.
- Validate its schema and integrity metadata.
- Compare proposed infrastructure costs against it.
- Never modify or replace baseline files.

Pull request workflows must not have permission to update trusted baselines.

## 5. Trusted Baseline Updates

Baseline updates are restricted to trusted workflows running after changes are merged into the protected default branch.

An update must:

1. Obtain the approved source revision.
2. Generate a fresh Terraform plan and Infracost estimate.
3. Validate the cost estimate.
4. Validate resource attribution.
5. Validate the applicable cost policy.
6. Generate the normalized baseline.
7. Validate the baseline schema and metadata.
8. Commit the updated snapshot.

A failed validation must prevent the update.

## 6. Integrity Controls

The baseline records:

- Source commit SHA to identify the source revision.
- Policy version to identify the policy release.
- Policy SHA-256 to identify the exact policy contents.
- Generation timestamp to establish when the snapshot was created.

Git history provides an auditable record of baseline changes.

Baseline updates must be serialized to prevent concurrent workflows from overwriting one another.

A baseline must not be accepted solely because its JSON is syntactically valid.

## 7. Cost Consistency

The baseline total represents the normalized monthly cost of its recorded resources.

The evaluator must verify that:

- Resource addresses are unique.
- Resource costs are valid and non-negative.
- The recorded total agrees with the resource-level costs within the defined monetary precision.
- Resource Environment tags match the baseline environment.
- Required attribution tags are present.

Missing or inconsistent cost information must result in ERROR rather than silently producing a trusted snapshot.

## 8. Baseline Lifecycle

Initial baseline files will be generated only after Terraform fixtures and Infracost estimation are operational.

Placeholder or invented cost snapshots must not be treated as trusted baselines.

Schema changes must be versioned and validated before existing snapshots are migrated.

## 9. Security Boundary

Only trusted default-branch workflows may write baseline snapshots.

Untrusted pull requests must never receive baseline write permissions or privileged credentials.
