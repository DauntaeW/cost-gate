# Evidence EG-06–EG-10: Advanced Validation and Regression Evidence

## EG-06 — Uncertainty, unsupported pricing, stale metadata and policy integrity

Phase 6 acceptance progressively added controls for usage-assumption exposure, unsupported pricing, estimate freshness, expected region and policy transitions.

Verified runs:
- [Phase 6A uncertainty acceptance](https://github.com/DaunteW/cost-gate/actions/runs/51664192763) — success. Usage-assumption cost was USD 1.24 against a total of USD 9.632; measured usage share was 12.87375%, below the dev maximum of 25%. This ratio is an exposure measure, not a statistical confidence interval.
- [Phase 6C policy governance validation](https://github.com/DaunteW/cost-gate/actions/runs/51678833370) — success. Governance tests cover exact-byte policy hashes, SemVer progression, approved transition pairs and weakening approval.
- [Phase 6D plan-to-cost reconciliation](https://github.com/DaunteW/cost-gate/actions/runs/51854789337) — main-branch validation success. The accepted integration reported one planned resource, one estimated resource, zero missing estimates and zero unsupported resources.
- [Phase 6E adversarial validation](https://github.com/DaunteW/cost-gate/actions/runs/51892049065) — main-branch validation success. The regression suite included malformed monetary values, duplicate identities, invalid metadata, inconsistent totals and malformed plan/report inputs. The run completed successfully.

The pricing-integrity contract enforces a maximum estimate age of 24 hours and the configured expected region. The AWS pricing catalog's authoritative update timestamp is not exposed by the current Infracost JSON contract; catalog freshness is explicitly reported as unverifiable, not asserted to be fresh.

## EG-07 — Missing estimate for a planned Terraform resource

The plan reconciliation engine independently compares Terraform's proposed managed-resource inventory with normalized Infracost resource identities. A planned resource without an estimate is DENY. Unsupported pricing is also DENY; estimate-only resources, duplicate identities and structural mismatches are ERROR.

The Phase 6G acceptance matrix includes a dedicated missing-estimate scenario with expected and actual result DENY.

## EG-08 — Malformed and adversarial inputs

The Phase 6E validation work expanded negative tests for malformed, negative, non-finite and excessive monetary values; duplicate resource identities; invalid tags; malformed policy versions/hashes; inconsistent resource and summary totals; unsupported currencies; unexpected regions; malformed Terraform plans; and unexpected schema fields.

The design distinguishes policy DENY from evaluator ERROR. Invalid inputs do not become successful zero-cost evaluations.

## EG-09 — Deterministic policy evaluation

- Deterministic validation run: [#51984470872](https://github.com/DaunteW/cost-gate/actions/runs/51984470872).
- Conclusion: success.
- Artifact: `deterministic-execution-evidence-51984470872`.
- Artifact ID: `17925986911`.
- Five repeated output files were byte-identical.
- Each output was 998 bytes.
- Shared SHA-256: `905e515a42227a9646aed49e7de27a8c81fd63250cfe31523613fcf67bec62e2`.
- Evidence recorded `all_hashes_match=true`, `byte_identical=true`, `repetitions=5`, status PASS.

This proves repeatability for the fixed evaluator inputs and runtime used by that run. It does not guarantee future external pricing data will remain unchanged.

## EG-10 — Phase 6G integrated acceptance

- Main-branch acceptance run: [#51988970322](https://github.com/DaunteW/cost-gate/actions/runs/51988970322).
- Merge commit: `1caa81dd560f31581cf8ec884a2f4d3346f31e1c`.
- Acceptance artifact: `phase-6g-acceptance-51988970322`.
- Artifact ID: `17927397716`.
- Artifact SHA-256: `2a7f4e320c72bb4fc6c116f0a713d73ea60bf0531d60fed8a1e24cc4ce9b034e`.
- Artifact retention at publication: 90 days.
- Acceptance result: 14 of 14 scenarios passed; zero failed.

The 14 scenarios covered valid estimates, uncertainty threshold denial, unsupported pricing, stale metadata, missing pricing metadata, wrong region, unapproved policy modification, same-version content change, fully reconciled Terraform plan, missing estimate, malformed monetary input, duplicate resource identity, inconsistent totals and repeated identical evaluations.

### Main-branch integration beyond synthetic acceptance fixtures

The same Phase 6G main run also executed the actual Infracost fixture integration job successfully. It generated and evaluated seven normalized reports with expected outcomes:

| Fixture | Result |
|---|---|
| pass | PASS |
| budget-exceeded | DENY |
| resource-cap-exceeded | DENY |
| missing-tags | DENY |
| usage-based | PASS |
| usage-based-hcl | PASS |
| usage-based-plan-json | PASS |

The job completed the usage-assumption checks, report-contract validation, normalization, attribution generation, pricing-integrity metadata, baseline generation and policy evaluation. Its artifact was `infracost-fixture-estimates-51988970322` (ID `17927961927`, 7-day retention at publication).

Related main-branch checks:
- [Terraform fixture validation](https://github.com/DaunteW/cost-gate/actions/runs/51988970194) — success.
- [Deterministic policy validation](https://github.com/DaunteW/cost-gate/actions/runs/51988970314) — success.

## Review pointers

- [Architecture](../docs/ARCHITECTURE.md)
- [Threat Model](../docs/THREAT_MODEL.md)
- [Operations](../docs/OPERATIONS.md)
- [Advanced Validation](../docs/ADVANCED_VALIDATION.md)
- [Adversarial Validation](../docs/ADVERSARIAL_VALIDATION.md)
- [Plan-to-Cost Reconciliation](../docs/PLAN_COST_RECONCILIATION.md)
- [Deterministic Execution](../docs/DETERMINISTIC_EXECUTION.md)

## Retention and reproducibility caveat

GitHub Actions artifacts are temporary. This record preserves run URLs, commit identity, artifact names/IDs, hashes and observed results. The permanent source of truth for current behavior is the version-controlled code and workflow at the referenced commit; the historical run is evidence of that specific execution.
