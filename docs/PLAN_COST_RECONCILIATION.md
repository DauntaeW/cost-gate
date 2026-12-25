# Terraform Plan-to-Cost Reconciliation

## Purpose

This control verifies that Infracost's normalized estimate covers the proposed managed-resource inventory in Terraform's `planned_values`. It is separate from report-total reconciliation: arithmetic consistency does not prove resource coverage.

## Matching contract

- Match on the exact Terraform resource address.
- Require the Terraform resource type and Infracost resource type to match.
- Traverse the root module and all child modules.
- Exclude data sources (`mode=data`).
- Use `planned_values` as the proposed post-plan inventory.
- Delete-only changes are not proposed resources; create, update, no-op, and both replacement orderings remain in scope.
- Reject duplicate identities rather than guessing which record is authoritative.

## Outcomes

| Condition | Outcome |
|---|---|
| Every planned managed resource has one matching estimate | PASS |
| Planned resource has no estimate | DENY |
| Matching estimate is marked unsupported by Infracost | DENY and identify resource |
| Estimate has no corresponding planned resource | ERROR |
| Duplicate address or resource type mismatch | ERROR |
| Missing, malformed, or conflicting region metadata | ERROR |

Unsupported resources are not assumed to cost zero. The report identifies them and the gate denies the estimate until support or an explicit future exception contract is introduced.

## Region integrity

The engine extracts the constant AWS provider region from Terraform plan configuration. If pricing metadata is supplied, its region must match the plan. A caller may also supply `--expected-region` to enforce an environment-specific region.

## CLI

```bash
python scripts/plan_cost_reconciliation.py \
  --plan plan.tfplan.json \
  --report normalized-infracost.json \
  --pricing-metadata pricing-metadata.json \
  --expected-region us-east-1 \
  --output reconciliation.json
```

Exit codes: `0` PASS, `1` DENY, `2` ERROR. All outcomes write machine-readable JSON. The command never converts missing or unsupported resources into zero-cost PASS.

## Limitations

The initial contract targets one Terraform plan and one normalized Infracost report. Multi-provider/multi-region plans are rejected as ambiguous rather than partially reconciled. Only explicit constant provider regions are accepted; dynamically derived regions require a future plan-metadata contract. Data sources are excluded because they are not managed billable resources in the proposed infrastructure inventory.
