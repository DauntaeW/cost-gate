# Architecture Decision Records

This directory records significant architectural choices in Cost Gate. ADRs are append-only decision history: when a decision is superseded, add a new ADR and update the status here rather than rewriting historical context.

| ADR | Decision | Status |
|---|---|---|
| [0001](0001-infracost-as-estimation-engine.md) | Use Infracost as the Terraform cost estimation engine | Accepted |
| [0002](0002-custom-python-policy-evaluator.md) | Keep policy evaluation in a dedicated Python engine | Accepted |
| [0003](0003-fail-closed-unknown-costs.md) | Fail closed when cost coverage or input validity is unknown | Accepted |
| [0004](0004-environment-specific-provenance-controlled-baselines.md) | Use environment-specific, provenance-controlled baselines | Accepted |
| [0005](0005-governed-policy-transitions.md) | Govern policy changes through versioned, approved transitions | Accepted |
| [0006](0006-deterministic-policy-evaluation.md) | Require deterministic, canonical policy evaluation | Accepted |
| [0007](0007-separate-terraform-plan-cost-reconciliation.md) | Reconcile Terraform plans separately from cost estimation | Accepted |

## ADR format

Each record captures:
- **Context:** the problem and constraints.
- **Decision:** the selected approach.
- **Alternatives considered:** credible options not selected.
- **Consequences:** benefits, costs, operational implications and residual limitations.

These records describe the current implementation and the rationale for it. They do not imply that the system has no remaining limitations; see [Architecture](../ARCHITECTURE.md), [Threat Model](../THREAT_MODEL.md) and [Operations](../OPERATIONS.md).
