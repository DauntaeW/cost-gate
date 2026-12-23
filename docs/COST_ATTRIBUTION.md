# Cost Attribution

## Purpose

Cost Gate generates deterministic monthly cost allocations across the organizational dimensions already required by the cost policy: **Environment**, **Owner**, and **Project**. Attribution is derived from normalized Infracost resource records; it is not an AWS billing export or realized-spend report.

## Contract

The engine consumes the cost policy's \`attribution.required_tags\` and \`attribution.environment_tag_values\`, plus a normalized Cost Gate report (version 1.0.0, USD, monthly). Every resource must have non-empty Environment, Owner, and Project tags. Environment must be policy-approved. Missing or invalid attribution fails closed; untagged costs are never silently assigned to an unallocated bucket.

## Aggregation

The engine emits independent groupings by Environment, Owner/team, and Project. Each grouping includes monthly USD cost and resource count. Each dimension must reconcile exactly, using Decimal arithmetic, to the normalized report total. The output also includes a sorted resource inventory with address, resource type, attribution keys, and monthly cost.

Zero-cost resources remain in resource counts and attribution groups. An empty inventory reconciles to zero. Output ordering is deterministic.

## CLI

\`\`\`bash
python scripts/cost_attribution.py --policy policies/cost-policy.json --report artifacts/normalized/report.json --output artifacts/attribution/report.json --markdown artifacts/attribution/report.md
\`\`\`

Exit code 0 means attribution succeeded; exit code 2 means input, contract, or output processing failed. The engine does not replace the cost policy evaluator: budget, per-resource cap, and PR allow/deny decisions remain in that layer.

## Security and scope

The engine is read-only. It does not query AWS APIs, access billing data, mutate baselines, or deploy infrastructure. Cost figures remain estimates subject to the limitations in [the estimation model](ESTIMATION_MODEL.md).
