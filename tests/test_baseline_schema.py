import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker


ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "baselines" / "baseline.schema.json"


def make_baseline():
    return {
        "schema_version": "1.0.0",
        "environment": "dev",
        "generated_at": "2026-12-15T15:00:00Z",
        "source_commit": "a" * 40,
        "policy_version": "1.0.0",
        "policy_sha256": "b" * 64,
        "currency": "USD",
        "monthly_total_usd": "20.123456789",
        "estimator": {
            "name": "infracost",
            "version": "2.23.0"
        },
        "resources": [
            {
                "address": "aws_instance.example",
                "type": "aws_instance",
                "monthly_cost_usd": "20.123456789",
                "tags": {
                    "Environment": "dev",
                    "Owner": "platform-engineering",
                    "Project": "cost-gate"
                }
            }
        ]
    }


class BaselineSchemaTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        with SCHEMA_PATH.open(
            "r",
            encoding="utf-8-sig"
        ) as file:
            cls.schema = json.load(file)

        Draft202012Validator.check_schema(cls.schema)

        cls.validator = Draft202012Validator(
            cls.schema,
            format_checker=FormatChecker()
        )

    def assert_valid(self, baseline):
        errors = list(
            self.validator.iter_errors(baseline)
        )

        self.assertEqual(
            errors,
            [],
            msg="\n".join(error.message for error in errors)
        )

    def assert_invalid(self, baseline):
        errors = list(
            self.validator.iter_errors(baseline)
        )

        self.assertTrue(errors)

    def test_schema_is_valid_draft_2020_12(self):
        Draft202012Validator.check_schema(self.schema)

    def test_valid_baseline_passes(self):
        self.assert_valid(make_baseline())

    def test_empty_resource_inventory_with_zero_cost_passes(self):
        baseline = make_baseline()
        baseline["resources"] = []
        baseline["monthly_total_usd"] = "0"

        self.assert_valid(baseline)

    def test_invalid_environment_is_rejected(self):
        baseline = make_baseline()
        baseline["environment"] = "development"

        self.assert_invalid(baseline)

    def test_invalid_schema_version_is_rejected(self):
        baseline = make_baseline()
        baseline["schema_version"] = "2.0.0"

        self.assert_invalid(baseline)

    def test_invalid_source_commit_is_rejected(self):
        baseline = make_baseline()
        baseline["source_commit"] = "invalid"

        self.assert_invalid(baseline)

    def test_invalid_policy_hash_is_rejected(self):
        baseline = make_baseline()
        baseline["policy_sha256"] = "invalid"

        self.assert_invalid(baseline)

    def test_invalid_policy_version_is_rejected(self):
        baseline = make_baseline()
        baseline["policy_version"] = "1.0"

        self.assert_invalid(baseline)

    def test_non_usd_currency_is_rejected(self):
        baseline = make_baseline()
        baseline["currency"] = "EUR"

        self.assert_invalid(baseline)

    def test_numeric_money_value_is_rejected(self):
        baseline = make_baseline()
        baseline["monthly_total_usd"] = 20.12

        self.assert_invalid(baseline)

    def test_negative_money_value_is_rejected(self):
        baseline = make_baseline()
        baseline["monthly_total_usd"] = "-20.12"

        self.assert_invalid(baseline)

    def test_scientific_notation_is_rejected(self):
        baseline = make_baseline()
        baseline["monthly_total_usd"] = "2e1"

        self.assert_invalid(baseline)

    def test_leading_zero_money_value_is_rejected(self):
        baseline = make_baseline()
        baseline["monthly_total_usd"] = "020.12"

        self.assert_invalid(baseline)

    def test_missing_environment_tag_is_rejected(self):
        baseline = make_baseline()
        del baseline["resources"][0]["tags"]["Environment"]

        self.assert_invalid(baseline)

    def test_missing_owner_tag_is_rejected(self):
        baseline = make_baseline()
        del baseline["resources"][0]["tags"]["Owner"]

        self.assert_invalid(baseline)

    def test_missing_project_tag_is_rejected(self):
        baseline = make_baseline()
        del baseline["resources"][0]["tags"]["Project"]

        self.assert_invalid(baseline)

    def test_invalid_resource_environment_is_rejected(self):
        baseline = make_baseline()
        baseline["resources"][0]["tags"]["Environment"] = "development"

        self.assert_invalid(baseline)

    def test_invalid_resource_type_is_rejected(self):
        baseline = make_baseline()
        baseline["resources"][0]["type"] = "google_compute_instance"

        self.assert_invalid(baseline)

    def test_unknown_top_level_field_is_rejected(self):
        baseline = make_baseline()
        baseline["unexpected"] = True

        self.assert_invalid(baseline)

    def test_unknown_resource_field_is_rejected(self):
        baseline = make_baseline()
        baseline["resources"][0]["unexpected"] = True

        self.assert_invalid(baseline)

    def test_invalid_timestamp_is_rejected(self):
        baseline = make_baseline()
        baseline["generated_at"] = "not-a-timestamp"

        self.assert_invalid(baseline)


if __name__ == "__main__":
    unittest.main()