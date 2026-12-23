# Phase 4 End-to-End Evidence

## Purpose

This document records the acceptance evidence for trusted environment baselines,
PR cost evaluation, policy enforcement, and baseline integrity governance.
All Terraform, Infracost, and Python test execution occurs on GitHub Actions
runners. The workflows use mock AWS credentials and do not deploy infrastructure.

## Automated end-to-end evidence

The manually dispatched
`.github/workflows/phase-4-evidence.yml` workflow is restricted to the
repository's protected `main` branch and serialized with
`cancel-in-progress: false`.

It reuses the trusted Infracost inspection workflow, then downloads the
run-scoped generated artifact and independently verifies:

- Dev, staging, and prod baseline files and their validator PASS results.
- Environment identity, source commit, policy digest, resource count, and
  expected deterministic fixture monthly totals.
- Baseline provenance and monotonic transition governance against the
  checked-out main revision.
- Expected PASS/DENY outcomes and exact policy IDs for budget, resource-cap,
  attribution, and usage-based fixtures.

The workflow publishes a consolidated
`phase-4-end-to-end-evidence-<run-id>` artifact containing the baseline
summary, governance result, and policy fixture summary. The reusable
Infracost workflow separately publishes raw estimates, normalized reports,
policy results, and generated baseline snapshots.

## Acceptance evidence already verified

The following repository history contains successful demonstrations:

| Capability | Evidence |
|---|---|
| Trusted initial baseline generation | Infracost Inspection run [51420280316](https://github.com/DaunteW/cost-gate/actions/runs/51420280316) |
| Trusted baseline refresh on protected main | Trusted Baseline Update run [51431571610](https://github.com/DaunteW/cost-gate/actions/runs/51431571610) |
| PR below-budget approval | [PR #1](https://github.com/DaunteW/cost-gate/pull/1) |
| Total-budget denial | [PR #2](https://github.com/DaunteW/cost-gate/pull/2) |
| Resource-cap denial while total remains under budget | [PR #3](https://github.com/DaunteW/cost-gate/pull/3) |
| Baseline integrity/provenance workflow | [PR #10](https://github.com/DaunteW/cost-gate/pull/10) |

The original trusted environment snapshots were generated with these fixture
estimates:

| Environment | Resources | Monthly estimate |
|---|---:|---:|
| dev | 1 | $8.392 |
| staging | 1 | $15.984 |
| prod | 2 | $62.336 |

These are synthetic fixture estimates, not actual AWS spend.

## Negative and fail-closed coverage

The automated test suite includes rejection of malformed schema data,
duplicate resource addresses, non-reconciling totals, environment and
attribution mismatches, policy version/hash mismatch, unsupported pricing,
untrusted source commits, stale/replayed transitions, timestamp rollback,
future timestamps, and missing environment snapshots.

The policy fixture workflow verifies:
- `budget-exceeded` denies with `COST-BUDGET-001`.
- `resource-cap-exceeded` denies with `COST-RESOURCE-001` while remaining
  below the overall budget.
- `missing-tags` denies with `COST-ATTRIBUTION-001`.
- Compliant and usage-based fixtures pass.

## Operational and security boundaries

- PR evaluation and baseline governance have read-only repository permissions.
- Baseline refresh is manually initiated from protected main and serialized.
- Baseline proposals are artifacts; promotion occurs through a reviewed PR.
- No workflow writes baseline snapshots directly to main.
- Fork PRs do not receive the Infracost secret or execute trusted baseline
  governance.
- Terraform uses plan/validation operations only; no apply or AWS deployment.
- Infracost values depend on pricing data and declared usage assumptions.
  Provenance integrity does not make estimates equivalent to observed spend.

## Final acceptance

Phase 4 is complete only after a successful main-branch execution of
`.github/workflows/phase-4-evidence.yml`, with its consolidated artifact
retained and reviewed. The artifact run ID, source commit, and SHA-256 digest
should be added to this document after execution.
