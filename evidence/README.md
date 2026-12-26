# Cost Gate — Verification Evidence

This directory is the permanent, version-controlled index of verified demonstrations and acceptance results. It records what was tested, the source revision or pull request, and the corresponding GitHub Actions evidence.

**Evidence policy**
- GitHub workflow runs and pull requests are the primary execution records.
- Workflow artifacts are run-scoped and expire according to their configured retention. This index records artifact IDs, hashes and retention where verified; it does not imply expired artifacts remain downloadable.
- No raw Terraform plan, secret, token or potentially sensitive infrastructure payload is committed here.
- A workflow result applies only to the commit SHA and event shown by that run.
- Historical run links are evidence of the recorded execution, not a guarantee that the workflow will pass against future code.

## Demonstration index

| Evidence | Demonstration | Result | Record |
|---|---|---|---|
| EG-01 | Valid proposal accepted | PASS | [PR demonstrations](pr-cost-gate-demonstrations.md) |
| EG-02 | Environment budget exceeded | DENY | [PR demonstrations](pr-cost-gate-demonstrations.md) |
| EG-03 | Resource cap exceeded while total remains under budget | DENY | [PR demonstrations](pr-cost-gate-demonstrations.md) |
| EG-04 | Environment baseline provenance and integrity | PASS | [Baseline integrity](baseline-integrity.md) |
| EG-05 | Cost attribution and tag enforcement | PASS / DENY as expected | [Attribution](cost-attribution.md) |
| EG-06 | Unsupported pricing, stale metadata and policy tampering | DENY as expected | [Advanced validation](advanced-validation.md) |
| EG-07 | Terraform plan missing an estimate | DENY | [Advanced validation](advanced-validation.md) |
| EG-08 | Malformed/adversarial input | ERROR | [Advanced validation](advanced-validation.md) |
| EG-09 | Repeated evaluation produces identical output | PASS | [Advanced validation](advanced-validation.md) |
| EG-10 | Integrated Phase 6 acceptance matrix | 14/14 PASS | [Advanced validation](advanced-validation.md) |

## Verified run references

| Phase / purpose | GitHub Actions run | Verified result |
|---|---|---|
| Phase 4 baseline acceptance | [#51444377035](https://github.com/DaunteW/cost-gate/actions/runs/51444377035) | Success |
| Phase 5 Infracost attribution inspection | [#51640885428](https://github.com/DaunteW/cost-gate/actions/runs/51640885428) | Success |
| Phase 6A uncertainty acceptance | [#51664192763](https://github.com/DaunteW/cost-gate/actions/runs/51664192763) | Success |
| Phase 6C policy governance main validation | [#51678833370](https://github.com/DaunteW/cost-gate/actions/runs/51678833370) | Success |
| Phase 6D Terraform reconciliation main validation | [#51854789337](https://github.com/DaunteW/cost-gate/actions/runs/51854789337) | Success |
| Phase 6E adversarial validation main validation | [#51892049065](https://github.com/DaunteW/cost-gate/actions/runs/51892049065) | Success |
| Phase 6F deterministic validation | [#51984470872](https://github.com/DaunteW/cost-gate/actions/runs/51984470872) | Success |
| Phase 6G end-to-end acceptance and Infracost integration | [#51988970322](https://github.com/DaunteW/cost-gate/actions/runs/51988970322) | Success |

## Records

- [PR cost-gate demonstrations](pr-cost-gate-demonstrations.md)
- [Baseline integrity](baseline-integrity.md)
- [Cost attribution](cost-attribution.md)
- [Advanced validation and deterministic execution](advanced-validation.md)

## Evidence interpretation

A PASS means the specified inputs satisfied the implemented controls. A DENY means a valid evaluation found a policy violation or prohibited incomplete-pricing condition. An ERROR means the system could not establish a trustworthy evaluation. DENY and ERROR are both blocking outcomes; neither is a successful zero-cost result.

Cost Gate evaluates modeled infrastructure cost. It does not establish actual AWS spend, guarantee that every service or usage dimension is priced, or replace AWS billing and monitoring controls.
