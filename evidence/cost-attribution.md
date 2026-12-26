# Evidence EG-05: Cost Attribution and Tag Enforcement

## Purpose

Demonstrate that normalized infrastructure costs can be grouped by Environment, Owner and Project, and that missing required attribution is not silently assigned to an unowned bucket.

## Verified acceptance evidence

- Phase 5 Infracost Inspection run: [#51640885428](https://github.com/DaunteW/cost-gate/actions/runs/51640885428).
- Run conclusion: success.
- Evidence artifact: `phase-5-attribution-evidence-51640885428`.
- Artifact ID: `17791196007`.
- Artifact SHA-256: `fa15a196acea908f02b6d32a0cc8dbe86133be5ae0cef0567aa1697dd8f0d1fe`.

The accepted evidence contained nine JSON attribution reports and nine Markdown reports. All nine JSON reports reconciled. Across Environment, Owner and Project dimensions, all 27 dimension totals reconciled to their corresponding source report totals. Missing required tags failed closed.

## Demonstrated behavior

- Costs are grouped independently by Environment, Owner and Project.
- Resource counts and monthly amounts are retained for each grouping.
- Decimal arithmetic is used for reconciliation.
- Missing, empty or invalid required tags produce a blocking outcome rather than an arbitrary unallocated assignment.
- Attribution reports are derived from normalized estimate data; they are not AWS billing reports.

## Review pointers

- [Cost Attribution](../docs/COST_ATTRIBUTION.md)
- `scripts/cost_attribution.py`
- `.github/workflows/infracost-inspection.yml`
- `policies/cost-policy.json`

## Evidence handling

The artifact ID and digest are permanent references in this record, but the artifact itself is subject to GitHub's configured retention period. The workflow run remains the primary source for execution metadata.
