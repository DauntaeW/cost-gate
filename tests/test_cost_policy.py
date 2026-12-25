
import json
import tempfile
import unittest
import io
from decimal import Decimal
from pathlib import Path
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from scripts.cost_policy import (
    PolicyError,
    evaluate_cost_policy,
    load_json,
    main,
)

def make_policy():
    return {
        "policy_version": "1.0.0",
        "currency": "USD",
        "cost_period": "monthly",
        "environments": {
            "dev": {
                "monthly_budget_usd": 100,
                "default_resource_monthly_cap_usd": 50,
                "resource_type_caps_usd": {},
            },
            "staging": {
                "monthly_budget_usd": 300,
                "default_resource_monthly_cap_usd": 100,
                "resource_type_caps_usd": {},
            },
            "prod": {
                "monthly_budget_usd": 1000,
                "default_resource_monthly_cap_usd": 250,
                "resource_type_caps_usd": {},
            },
        },
        "attribution": {
            "required_tags": ["Environment", "Owner", "Project"],
            "environment_tag_values": ["dev", "staging", "prod"],
        },
        "estimation": {
            "usage_assumptions_documentation_required": True,
            "uncertainty_disclosure_required": True,
        },
    }

def make_report(cost="20"):
    return {
        "report_version": "1.0.0",
        "currency": "USD",
        "summary": {
            "resource_count": 1,
            "costed_resource_count": 1,
            "total_monthly_cost_usd": cost,
            "resource_total_monthly_cost_usd": cost,
            "reconciled": True,
        },
        "resources": [
            {
                "resource_id": "project|aws_instance.example",
                "address": "aws_instance.example",
                "type": "aws_instance",
                "tags": {
                    "Environment": "dev",
                    "Owner": "platform",
                    "Project": "cost-gate",
                },
                "is_supported": True,
                "is_free": False,
                "unsupported_pricing": False,
                "base_monthly_cost_usd": cost,
                "usage_monthly_cost_usd": "0",
                "monthly_cost_usd": cost,
                "cost_components": [
                    {
                        "resource_address": "aws_instance.example",
                        "component_path": "aws_instance.example.cost_components[0]",
                        "name": "Compute",
                        "unit": "hours",
                        "price": "1",
                        "quantity": "20",
                        "base_monthly_cost_usd": cost,
                        "usage_monthly_cost_usd": "0",
                        "total_monthly_cost_usd": cost,
                        "usage_based": False,
                    }
                ],
            }
        ],
        "estimator": {
            "name": "infracost",
            "version": "2.23.0",
        },
    }

def make_uncertainty_policy():
    return {
        "uncertainty_policy_version": "1.0.0",
        "method": "usage_assumption_cost_ratio",
        "currency": "USD",
        "cost_period": "monthly",
        "max_usage_assumption_ratio": {
            "dev": 0.25,
            "staging": 0.20,
            "prod": 0.10,
        },
        "unsupported_pricing": "deny",
    }


class CostPolicyTests(unittest.TestCase):

    def test_compliant_report_passes(self):
        result = evaluate_cost_policy(
            make_policy(),
            make_report(),
            "dev",
        )

        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["summary"]["violation_count"], 0)

    def test_total_budget_violation_denies(self):
        result = evaluate_cost_policy(
            make_policy(),
            make_report("101"),
            "dev",
        )

        self.assertEqual(result["status"], "DENY")
        self.assertIn(
            "COST-BUDGET-001",
            [v["policy_id"] for v in result["violations"]],
        )

    def test_resource_cap_violation_denies_below_total_budget(self):
        policy = make_policy()
        report = make_report("60")

        result = evaluate_cost_policy(policy, report, "dev", make_uncertainty_policy())

        self.assertEqual(result["status"], "DENY")
        self.assertEqual(
            result["summary"]["projected_monthly_cost_usd"],
            "60",
        )
        self.assertEqual(
            result["summary"]["monthly_budget_usd"],
            "100",
        )
        self.assertIn(
            "COST-RESOURCE-001",
            [v["policy_id"] for v in result["violations"]],
        )

    def test_resource_type_cap_overrides_default_cap(self):
        policy = make_policy()
        policy["environments"]["dev"]["resource_type_caps_usd"] = {
            "aws_instance": 25,
        }

        result = evaluate_cost_policy(
            policy,
            make_report("30"),
            "dev",
        )

        self.assertIn(
            "COST-RESOURCE-001",
            [v["policy_id"] for v in result["violations"]],
        )

    def test_missing_required_tag_denies(self):
        report = make_report()
        del report["resources"][0]["tags"]["Owner"]

        result = evaluate_cost_policy(
            make_policy(),
            report,
            "dev",
        )

        self.assertIn(
            "COST-ATTRIBUTION-001",
            [v["policy_id"] for v in result["violations"]],
        )

    def test_environment_mismatch_denies(self):
        report = make_report()
        report["resources"][0]["tags"]["Environment"] = "prod"

        result = evaluate_cost_policy(
            make_policy(),
            report,
            "dev",
        )

        self.assertIn(
            "COST-ATTRIBUTION-003",
            [v["policy_id"] for v in result["violations"]],
        )

    def test_invalid_environment_tag_denies(self):
        report = make_report()
        report["resources"][0]["tags"]["Environment"] = "development"

        result = evaluate_cost_policy(
            make_policy(),
            report,
            "dev",
        )

        self.assertIn(
            "COST-ATTRIBUTION-002",
            [v["policy_id"] for v in result["violations"]],
        )

    def test_unsupported_pricing_is_error(self):
        report = make_report()
        report["resources"][0]["is_supported"] = False

        with self.assertRaises(PolicyError):
            evaluate_cost_policy(make_policy(), report, "dev", make_uncertainty_policy())

    def test_report_total_mismatch_is_error(self):
        report = make_report("20")
        report["summary"]["total_monthly_cost_usd"] = "25"

        with self.assertRaises(PolicyError):
            evaluate_cost_policy(make_policy(), report, "dev")

    def test_budget_equality_is_allowed(self):
        report = make_report("50")

        second_resource = dict(report["resources"][0])
        second_resource["resource_id"] = "project|aws_instance.second"
        second_resource["address"] = "aws_instance.second"
        second_resource["cost_components"][0]["resource_address"] = "aws_instance.second"
        second_resource["cost_components"][0]["component_path"] = "aws_instance.second.cost_components[0]"
        second_resource["cost_components"][0]["resource_address"] = "aws_instance.second"
        second_resource["cost_components"][0]["component_path"] = "aws_instance.second.cost_components[0]"

        report["resources"].append(second_resource)
        report["summary"]["resource_count"] = 2
        report["summary"]["costed_resource_count"] = 2
        report["summary"]["total_monthly_cost_usd"] = "100"
        report["summary"]["resource_total_monthly_cost_usd"] = "100"

        result = evaluate_cost_policy(
            make_policy(),
            report,
            "dev",
        )

        self.assertEqual(result["status"], "PASS")
        self.assertEqual(
            result["summary"]["projected_monthly_cost_usd"],
            "100",
        )

    def test_bom_json_is_supported(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "policy.json"
            path.write_text(
                '\ufeff{"policy_version": "1.0.0"}',
                encoding="utf-8",
            )

            result = load_json(path)

        self.assertEqual(result["policy_version"], "1.0.0")

    
    def test_unknown_top_level_policy_field_rejected(self):
        policy = make_policy()
        policy["unexpected_setting"] = True

        with self.assertRaisesRegex(PolicyError, "unexpected fields"):
            evaluate_cost_policy(policy, make_report(), "dev")

    def test_unknown_environment_policy_field_rejected(self):
        policy = make_policy()
        policy["environments"]["dev"]["unexpected_limit"] = 500

        with self.assertRaisesRegex(PolicyError, "unexpected fields"):
            evaluate_cost_policy(policy, make_report(), "dev")

    def test_unknown_attribution_policy_field_rejected(self):
        policy = make_policy()
        policy["attribution"]["unexpected_tag_rule"] = True

        with self.assertRaisesRegex(PolicyError, "unexpected fields"):
            evaluate_cost_policy(policy, make_report(), "dev")

    def test_unknown_estimation_policy_field_rejected(self):
        policy = make_policy()
        policy["estimation"]["unexpected_setting"] = True

        with self.assertRaisesRegex(PolicyError, "unexpected fields"):
            evaluate_cost_policy(policy, make_report(), "dev")

    def test_invalid_environment_tag_type_rejected(self):
        policy = make_policy()
        policy["attribution"]["environment_tag_values"] = [["dev"]]

        with self.assertRaises(PolicyError):
            evaluate_cost_policy(policy, make_report(), "dev")
    

    def test_resource_count_mismatch_is_rejected(self):
        report = make_report()
        report["summary"]["resource_count"] = 2

        with self.assertRaisesRegex(PolicyError, "resource_count mismatch"):
            evaluate_cost_policy(make_policy(), report, "dev")

    def test_costed_resource_count_mismatch_is_rejected(self):
        report = make_report()
        report["summary"]["costed_resource_count"] = 0

        with self.assertRaisesRegex(
            PolicyError,
            "costed_resource_count mismatch",
        ):
            evaluate_cost_policy(make_policy(), report, "dev")

    def test_resource_total_mismatch_is_rejected(self):
        report = make_report()
        report["summary"]["resource_total_monthly_cost_usd"] = "25"

        with self.assertRaisesRegex(
            PolicyError,
            "resource total does not reconcile",
        ):
            evaluate_cost_policy(make_policy(), report, "dev")

    def test_base_and_usage_cost_mismatch_is_rejected(self):
        report = make_report()
        report["resources"][0]["base_monthly_cost_usd"] = "15"

        with self.assertRaisesRegex(
            PolicyError,
            "base plus usage cost",
        ):
            evaluate_cost_policy(make_policy(), report, "dev")

    def test_free_resource_with_nonzero_cost_is_rejected(self):
        report = make_report()
        report["resources"][0]["is_free"] = True

        with self.assertRaisesRegex(
            PolicyError,
            "free resource cannot have a non-zero cost",
        ):
            evaluate_cost_policy(make_policy(), report, "dev")

    def test_missing_estimator_metadata_is_rejected(self):
        report = make_report()
        report.pop("estimator")

        with self.assertRaises(PolicyError):
            evaluate_cost_policy(make_policy(), report, "dev")



    def test_usage_assumption_ratio_within_limit_passes(self):
        policy = make_policy()
        report = make_report("20")
        resource = report["resources"][0]
        resource["base_monthly_cost_usd"] = "18"
        resource["usage_monthly_cost_usd"] = "2"
        resource["monthly_cost_usd"] = "20"
        resource["cost_components"][0]["base_monthly_cost_usd"] = "18"
        resource["cost_components"][0]["usage_monthly_cost_usd"] = "2"
        resource["cost_components"][0]["total_monthly_cost_usd"] = "20"

        result = evaluate_cost_policy(
            policy, report, "dev", make_uncertainty_policy()
        )

        self.assertEqual(result["status"], "PASS")
        self.assertEqual(
            result["estimation_uncertainty"]["usage_assumption_ratio"],
            "0.1",
        )
        self.assertEqual(
            result["estimation_uncertainty"]["usage_assumption_cost_usd"],
            "2",
        )

    def test_usage_assumption_ratio_over_limit_denies(self):
        policy = make_policy()
        report = make_report("20")
        resource = report["resources"][0]
        resource["base_monthly_cost_usd"] = "14"
        resource["usage_monthly_cost_usd"] = "6"
        resource["monthly_cost_usd"] = "20"
        resource["cost_components"][0]["base_monthly_cost_usd"] = "14"
        resource["cost_components"][0]["usage_monthly_cost_usd"] = "6"
        resource["cost_components"][0]["total_monthly_cost_usd"] = "20"

        result = evaluate_cost_policy(
            policy, report, "dev", make_uncertainty_policy()
        )

        self.assertEqual(result["status"], "DENY")
        self.assertIn(
            "COST-ESTIMATION-001",
            [item["policy_id"] for item in result["violations"]],
        )

    def test_zero_cost_report_has_zero_usage_assumption_ratio(self):
        report = make_report("0")
        resource = report["resources"][0]
        resource["is_free"] = True
        resource["base_monthly_cost_usd"] = "0"
        resource["monthly_cost_usd"] = "0"
        resource["cost_components"][0]["base_monthly_cost_usd"] = "0"
        resource["cost_components"][0]["total_monthly_cost_usd"] = "0"

        result = evaluate_cost_policy(
            make_policy(), report, "dev", make_uncertainty_policy()
        )

        self.assertEqual(result["status"], "PASS")
        self.assertEqual(
            result["estimation_uncertainty"]["usage_assumption_ratio"],
            "0",
        )

    def test_invalid_uncertainty_threshold_rejected(self):
        uncertainty = make_uncertainty_policy()
        uncertainty["max_usage_assumption_ratio"]["dev"] = 1.01

        with self.assertRaisesRegex(PolicyError, "must be <= 1"):
            evaluate_cost_policy(
                make_policy(), make_report(), "dev", uncertainty
            )


class CostPolicyCliTests(unittest.TestCase):

    def run_cli(self, policy, report, output):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            policy_path = root / "policy.json"
            uncertainty_policy_path = root / "uncertainty-policy.json"
            report_path = root / "report.json"
            output_path = root / output

            policy_path.write_text(
                json.dumps(policy),
                encoding="utf-8",
            )

            uncertainty_policy_path.write_text(
                json.dumps(make_uncertainty_policy()),
                encoding="utf-8",
            )

            report_path.write_text(
                json.dumps(report),
                encoding="utf-8",
            )

            stdout = io.StringIO()
            stderr = io.StringIO()

            with (
                patch(
                    "sys.argv",
                    [
                        "cost_policy.py",
                        "--policy",
                        str(policy_path),
                        "--report",
                        str(report_path),
                        "--uncertainty-policy",
                        str(uncertainty_policy_path),
                        "--environment",
                        "dev",
                        "--output",
                        str(output_path),
                    ],
                ),
                redirect_stdout(stdout),
                redirect_stderr(stderr),
            ):
                exit_code = main()

            result = json.loads(
                output_path.read_text(encoding="utf-8")
            )

            return exit_code, result, stdout.getvalue(), stderr.getvalue()

    def test_cli_pass_writes_json_and_returns_zero(self):
        exit_code, result, stdout, stderr = self.run_cli(
            make_policy(),
            make_report(),
            "results/pass.json",
        )

        self.assertEqual(exit_code, 0)
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_cli_deny_writes_json_and_returns_one(self):
        exit_code, result, stdout, stderr = self.run_cli(
            make_policy(),
            make_report("101"),
            "results/deny.json",
        )

        self.assertEqual(exit_code, 1)
        self.assertEqual(result["status"], "DENY")
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_cli_error_writes_json_and_returns_two(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            policy_path = root / "policy.json"
            uncertainty_policy_path = root / "uncertainty-policy.json"
            report_path = root / "report.json"
            output_path = root / "results/error.json"

            policy_path.write_text(
                json.dumps(make_policy()),
                encoding="utf-8",
            )

            uncertainty_policy_path.write_text(
                json.dumps(make_uncertainty_policy()),
                encoding="utf-8",
            )

            report_path.write_text(
                "{ invalid json",
                encoding="utf-8",
            )

            stdout = io.StringIO()
            stderr = io.StringIO()

            with (
                patch(
                    "sys.argv",
                    [
                        "cost_policy.py",
                        "--policy",
                        str(policy_path),
                        "--report",
                        str(report_path),
                        "--uncertainty-policy",
                        str(uncertainty_policy_path),
                        "--environment",
                        "dev",
                        "--output",
                        str(output_path),
                    ],
                ),
                redirect_stdout(stdout),
                redirect_stderr(stderr),
            ):
                exit_code = main()

            result = json.loads(
                output_path.read_text(encoding="utf-8")
            )

            self.assertEqual(exit_code, 2)
            self.assertEqual(result["status"], "ERROR")
            self.assertEqual(
                result["error"]["type"],
                "PolicyError",
            )
            self.assertIn(
                "Invalid JSON",
                result["error"]["message"],
            )
            self.assertEqual(stdout.getvalue(), "")
            self.assertEqual(stderr.getvalue(), "")


    def test_negative_infinite_nan_and_oversized_costs_are_rejected(self):
        from scripts.cost_policy import parse_cost
        for value in ("-0.01", "Infinity", "NaN", "1e999", "1000000000000.01"):
            with self.subTest(value=value), self.assertRaises(PolicyError):
                parse_cost(value, "adversarial_cost")

    def test_duplicate_resource_address_is_rejected_even_with_distinct_ids(self):
        report = make_report()
        duplicate = json.loads(json.dumps(report["resources"][0]))
        duplicate["resource_id"] = "different-project|aws_instance.example"
        report["resources"].append(duplicate)
        report["summary"]["resource_count"] = 2
        report["summary"]["costed_resource_count"] = 2
        report["summary"]["total_monthly_cost_usd"] = "40"
        report["summary"]["resource_total_monthly_cost_usd"] = "40"
        with self.assertRaisesRegex(PolicyError, "Duplicate resource address"):
            evaluate_cost_policy(make_policy(), report, "dev")

    def test_empty_tag_key_is_rejected(self):
        report = make_report()
        report["resources"][0]["tags"][""] = "unexpected"
        with self.assertRaisesRegex(PolicyError, "tag keys"):
            evaluate_cost_policy(make_policy(), report, "dev")

    def test_noncanonical_policy_semver_is_rejected(self):
        for version in ("01.0.0", "1.00.0", "1.0.00", "1.0", "v1.0.0"):
            policy = make_policy()
            policy["policy_version"] = version
            with self.subTest(version=version), self.assertRaisesRegex(PolicyError, "semantic version"):
                evaluate_cost_policy(policy, make_report(), "dev")

    def test_unexpected_normalized_report_field_is_rejected(self):
        report = make_report()
        report["unexpected"] = "must not be silently accepted"
        with self.assertRaisesRegex(PolicyError, "unexpected fields"):
            evaluate_cost_policy(make_policy(), report, "dev")



    def test_cost_component_totals_must_reconcile_with_resource(self):
        report = make_report()
        report["resources"][0]["cost_components"][0]["base_monthly_cost_usd"] = "19"
        report["resources"][0]["cost_components"][0]["total_monthly_cost_usd"] = "19"
        with self.assertRaisesRegex(PolicyError, "component totals do not reconcile"):
            evaluate_cost_policy(make_policy(), report, "dev")

    def test_malformed_cost_component_is_rejected(self):
        report = make_report()
        report["resources"][0]["cost_components"][0]["unexpected"] = "tampered"
        with self.assertRaisesRegex(PolicyError, "unexpected fields"):
            evaluate_cost_policy(make_policy(), report, "dev")

    def test_unknown_resource_tag_is_preserved_but_malformed_value_is_error(self):
        report = make_report()
        report["resources"][0]["tags"]["Unexpected"] = ["not", "a", "string"]
        with self.assertRaisesRegex(PolicyError, "tag keys"):
            evaluate_cost_policy(make_policy(), report, "dev")


if __name__ == "__main__":
    unittest.main()