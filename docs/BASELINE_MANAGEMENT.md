# Baseline Management

## 1. Purpose

Cost Gate maintains trusted monthly cost snapshots for dev, staging, and prod.
Baselines provide the reference point for evaluating proposed infrastructure
changes and tracking environment cost over time.

## 2. Baseline Format

Each baseline follows `baselines/baseline.schema.json` and records the schema
version, environment, UTC generation timestamp, source Git commit, cost policy
version and exact policy SHA-256, currency, monthly total, estimator metadata,
and resource-level cost and attribution data.

All monetary values are canonical, non-negative decimal strings. Numeric JSON
values and scientific notation are not accepted. Decimal arithmetic is used
for reconciliation; binary floating-point arithmetic is not used.

Raw Infracost output is not a trusted baseline format. The normalized report
produced by `scripts/infracost_report.py` is the generator input.

## 3. Generation Engine

`scripts/baseline_generator.py` converts one normalized Infracost report into
one environment-specific baseline.

The generator requires:

- A normalized report with report version `1.0.0` and USD currency.
- The production baseline schema.
- The exact cost policy JSON file.
- A target environment (`dev`, `staging`, or `prod`).
- A 40-character lowercase source commit SHA.
- An output path.

The generator carries forward the normalized report's Infracost estimator
name and version. A timestamp may be supplied for deterministic testing;
otherwise the generator uses the current UTC time.

The generator does not silently filter resources. Every resource in the input
report must have an Environment tag equal to the requested baseline
environment. Mixed-environment reports fail closed. This prevents a baseline
from appearing complete when resources were silently omitted.

The generator rejects duplicate Terraform addresses, malformed AWS resource
types, missing or empty required attribution tags, unsupported pricing,
invalid monetary values, and report-summary/resource-total mismatches.
Resource costs are summed with `Decimal` and serialized as canonical decimal
strings.

The baseline policy hash is calculated from the exact bytes read from the
policy file, including any UTF-8 BOM. The parsed policy object is validated
against the existing cost-policy contract and must match those exact bytes.
The generator then invokes the existing baseline validation logic before
writing the result.

The Infracost Inspection workflow maintains three independent, plan-only
Terraform fixtures under:

- `tests/fixtures/terraform/baseline-dev`
- `tests/fixtures/terraform/baseline-staging`
- `tests/fixtures/terraform/baseline-prod`

Each fixture uses the matching Environment tag and is estimated independently.
The workflow normalizes each report, generates its matching baseline, and runs
the production validator against it. A mismatch between fixture environment,
requested baseline environment, or resource tags fails closed.

These initial fixtures are synthetic portfolio workloads using mock AWS
credentials and are never applied. Their estimates demonstrate baseline
generation and environment isolation; they are not measurements of deployed
AWS resources, actual account spend, or production utilization. Usage-based
assumptions are not inferred for these baseline fixtures unless explicitly
configured in their own Infracost usage input.

Output is written atomically: the completed JSON is first written to a
temporary file in the destination directory and then replaced into place.
A failed generation must not leave a partial baseline.

## 4. CLI Contract

Example:

```bash
python scripts/baseline_generator.py \
  --report artifacts/normalized/pass.json \
  --schema baselines/baseline.schema.json \
  --policy policies/cost-policy.json \
  --environment dev \
  --source-commit "$GITHUB_SHA" \
  --output artifacts/baselines/dev.json
```

Optional `--generated-at` supports deterministic tests and reproducible
fixtures. The timestamp must be a valid RFC3339 date-time.

Exit codes:

- `0`: baseline generated and validated.
- `2`: generation or validation error; no trusted output is produced.

## 5. Environment Isolation

Each environment has an independent baseline:

- `baselines/dev.json`
- `baselines/staging.json`
- `baselines/prod.json`

A baseline must match its requested environment. A resource from another
environment is an error, not a resource to be silently discarded. An empty
inventory with a zero monthly total is valid under the baseline contract.

## 6. Validation Responsibilities

JSON Schema validates structural requirements and field formats. The baseline
validator additionally verifies:

- Unique Terraform resource addresses.
- Exact resource-cost reconciliation.
- Environment tag consistency.
- Required attribution tags.
- Policy version and exact-byte SHA-256 integrity.
- Policy currency and environment configuration.

The generator reuses this validator rather than maintaining a second,
divergent set of baseline acceptance rules.

## 7. Pull Request Access

Pull request evaluations may read and validate trusted baselines. They must
never modify or replace baseline files. Fork pull requests must not receive
baseline write permissions or privileged credentials.

## 8. Trusted Baseline Updates

Baseline updates are restricted to trusted workflows running after changes
are merged into the protected default branch. A future update workflow must
generate a fresh Terraform plan and Infracost estimate, validate the estimate
and attribution, generate the baseline, validate it, and only then commit it.

Phase 4C implements generation and CI verification. Phase 4D adds the three
environment-specific plan fixtures and generates validated baseline artifacts.
The artifacts are not committed automatically by the inspection workflow.
The initial tracked baseline snapshots are established from a successful run
on the protected default branch, preserving trusted source-commit provenance.


## 9. Integrity and Concurrency

The source commit identifies the code revision used to produce the snapshot.
The policy version and SHA-256 identify the exact policy contract used.
Git history provides an auditable record of baseline changes.

The `.github/workflows/baseline-update.yml` workflow is the trusted,
manually dispatched entry point for baseline refreshes. It requires the
workflow run to originate from `refs/heads/main`, verifies the repository
context, and serializes executions with a non-cancelling concurrency group.
It delegates estimate generation, normalization, baseline generation, and
semantic validation to the reusable Infracost Inspection workflow.

The update workflow has read-only repository permissions. It does not push
commits, overwrite tracked snapshots, or bypass branch protection. Instead,
it uploads the three generated and validated snapshots as a run-scoped
artifact for review. An operator must inspect the artifact and submit the
proposed snapshot changes through a normal pull request. The existing PR
checks validate those changes before merge. This keeps baseline mutation
behind normal review and required status checks.

The reusable inspection workflow remains available for manual diagnostic
runs. The trusted wrapper is the approved baseline-refresh entry point;
diagnostic runs do not acquire baseline write permissions.

Trusted baseline mutation must be serialized to prevent concurrent workflows
from overwriting one another. A baseline must never be accepted solely
because its JSON is syntactically valid. No workflow may write baseline
snapshots directly to protected `main`.

## 10. Baseline Transition Governance

`scripts/baseline_governance.py` validates a proposed baseline update against
the snapshots and policy that exist on the PR base revision. The
`.github/workflows/baseline-integrity.yml` workflow runs this check with full
Git history and read-only repository permissions.

For each of dev, staging, and prod, governance:

- Validates the existing snapshot against the base policy bytes and the
  proposed snapshot against the candidate policy bytes.
- Confirms the existing snapshot source commit is an ancestor of the PR base
  commit and the proposed source commit is an ancestor of the PR head commit.
- Rejects future generation timestamps.
- If a snapshot changes, requires a different source commit that descends from
  the previous snapshot's source commit, and a strictly later generation
  timestamp.
- Requires all three environment snapshots to remain present.

These checks reject unknown or unrelated provenance, stale/replayed snapshots,
timestamp rollback, and partial environment updates. A policy change requires
the proposed snapshots to be regenerated against the candidate policy. The
workflow emits a run-scoped JSON governance result and does not write
repository files.

The provenance check establishes Git ancestry, not the accuracy of the
underlying cloud usage assumptions. Baseline values remain estimates whose
uncertainty is documented in the estimation model.

## 11. Failure Behavior

Missing or inconsistent cost information, unsupported pricing, mixed
environments, invalid metadata, or failed validation results in ERROR.
Generation must fail closed and must not replace an existing valid baseline
with a partial or unvalidated document.
