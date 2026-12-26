# Evidence EG-04: Environment Baseline Integrity

## Purpose

Demonstrate that Cost Gate maintains independent environment baselines and validates their provenance and policy binding rather than treating a baseline as an arbitrary JSON file.

## Implemented controls

- Separate `dev`, `staging` and `prod` baseline snapshots.
- Schema validation and canonical monetary values.
- Source Git commit and generation timestamp.
- Exact cost-policy version and SHA-256 binding.
- Resource inventory, cost and attribution validation.
- Git ancestry and monotonic timestamp governance.
- Baseline proposals generated from trusted main and submitted through a reviewed PR; no direct workflow push to protected main.

## Verified acceptance evidence

- Main-branch Phase 4 acceptance run: [#51444377035](https://github.com/DaunteW/cost-gate/actions/runs/51444377035).
- Recorded result: successful.
- Acceptance artifact SHA-256: `fb8ab982f6d35c7a9561f21d387e307f199b8cab019dafbfa9b96cf34f50a18f`.
- Baseline monthly totals recorded at Phase 4 acceptance:
  - dev: USD 8.392/month
  - staging: USD 15.984/month
  - prod: USD 62.336/month

These values are fixture-generated modeled costs for the accepted baseline set, not actual AWS account spend.

## Review pointers

- [Baseline Management](../docs/BASELINE_MANAGEMENT.md)
- [Phase 4 Evidence](../docs/PHASE_4_EVIDENCE.md)
- `baselines/dev.json`
- `baselines/staging.json`
- `baselines/prod.json`
- `scripts/baseline_validator.py`
- `scripts/baseline_governance.py`
- `.github/workflows/baseline-integrity.yml`
- `.github/workflows/baseline-update.yml`

## Evidence handling

The workflow run is the primary execution record. The artifact hash is retained here as an integrity reference; it does not imply that the historical artifact remains downloadable beyond its configured retention.
