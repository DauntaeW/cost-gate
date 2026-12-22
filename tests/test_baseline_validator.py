
#!/usr/bin/env python3
"""Unit tests for the Cost Gate baseline validator."""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

# Support importing repository scripts during unittest discovery.
ROOT = Path(__file__).resolve().parents[1]

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.baseline_validator import (
    BaselineValidationError,
    main,
    validate_baseline,
)


def build_policy() -> dict:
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
            "required_tags": [
                "Environment",
                "Owner",
                "Project",
            ],
            "environment_tag_values": [
                "dev",
                "staging",
                "prod",
            ],
        },
        "estimation": {
            "usage_assumptions_documentation_required": True,
            "uncertainty_disclosure_required": True,
        },
    }


def build_schema() -> dict:
    return json.loads(
        (ROOT / "baselines" / "baseline.schema.json").read_text(
            encoding="utf-8-sig"
        )
    )


def build_baseline(
    policy: dict,
    policy_bytes: bytes,
) -> dict:
    return {
        "schema_version": "1.0.0",
        "environment": "dev",
        "generated_at": "2026-12-22T12:00:00Z",
        "source_commit": "a" * 40,
        "policy_version": policy["policy_version"],
        "policy_sha256": hashlib.sha256(policy_bytes).hexdigest(),
        "currency": "USD",
        "monthly_total_usd": "25.00",
        "estimator": {
            "name": "infracost",
            "version": "2.23.0",
        },
        "resources": [
            {
                "address": "aws_instance.app",
                "type": "aws_instance",
                "monthly_cost_usd": "25.00",
                "tags": {
                    "Environment": "dev",
                    "Owner": "platform-engineering",
                    "Project": "cost-gate",
                },
            }
        ],
    }


class BaselineValidatorTests(unittest.TestCase):

    def setUp(self):
        self.policy = build_policy()
        self.policy_bytes = (
            json.dumps(self.policy, indent=2) + "\n"
        ).encode("utf-8")

        self.schema = build_schema()
        self.baseline = build_baseline(
            self.policy,
            self.policy_bytes,
        )

    def validate(self):
        return validate_baseline(
            self.baseline,
            self.schema,
            self.policy,
            self.policy_bytes,
        )

    def test_valid_baseline_returns_pass(self):
        result = self.validate()

        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["environment"], "dev")
        self.assertEqual(result["policy_version"], "1.0.0")
        self.assertEqual(
            result["summary"]["monthly_total_usd"],
            "25.00",
        )
        self.assertEqual(
            result["summary"]["resource_count"],
            1,
        )

    def test_empty_resource_inventory_with_zero_total_is_valid(self):
        self.baseline["resources"] = []
        self.baseline["monthly_total_usd"] = "0"

        result = self.validate()

        self.assertEqual(result["status"], "PASS")
        self.assertEqual(
            result["summary"]["resource_count"],
            0,
        )
        self.assertEqual(
            result["summary"]["monthly_total_usd"],
            "0",
        )

    def test_invalid_schema_is_rejected(self):
        self.baseline["schema_version"] = "2.0.0"

        with self.assertRaises(BaselineValidationError):
            self.validate()

    def test_invalid_timestamp_is_rejected(self):
        self.baseline["generated_at"] = "not-a-timestamp"

        with self.assertRaises(BaselineValidationError):
            self.validate()

    def test_duplicate_resource_addresses_are_rejected(self):
        duplicate = dict(self.baseline["resources"][0])
        self.baseline["resources"].append(duplicate)
        self.baseline["monthly_total_usd"] = "50.00"

        with self.assertRaisesRegex(
            BaselineValidationError,
            "Duplicate Terraform resource address",
        ):
            self.validate()

    def test_resource_cost_total_mismatch_is_rejected(self):
        self.baseline["monthly_total_usd"] = "30.00"

        with self.assertRaisesRegex(
            BaselineValidationError,
            "does not reconcile",
        ):
            self.validate()

    def test_environment_tag_mismatch_is_rejected(self):
        self.baseline["resources"][0]["tags"]["Environment"] = "prod"

        with self.assertRaisesRegex(
            BaselineValidationError,
            "does not match baseline environment",
        ):
            self.validate()

    def test_empty_required_attribution_tag_is_rejected(self):
        self.baseline["resources"][0]["tags"]["Owner"] = ""

        with self.assertRaises(BaselineValidationError):
            self.validate()

    def test_missing_required_attribution_tag_is_rejected(self):
        del self.baseline["resources"][0]["tags"]["Project"]

        with self.assertRaises(BaselineValidationError):
            self.validate()

    def test_policy_version_mismatch_is_rejected(self):
        self.baseline["policy_version"] = "2.0.0"

        with self.assertRaisesRegex(
            BaselineValidationError,
            "policy_version does not match",
        ):
            self.validate()

    def test_policy_hash_mismatch_is_rejected(self):
        self.baseline["policy_sha256"] = "0" * 64

        with self.assertRaisesRegex(
            BaselineValidationError,
            "policy_sha256 does not match",
        ):
            self.validate()

    def test_policy_currency_mismatch_is_rejected(self):
        self.baseline["currency"] = "EUR"

        with self.assertRaises(BaselineValidationError):
            self.validate()

    def test_invalid_policy_is_rejected(self):
        invalid_policy = dict(self.policy)
        invalid_policy["unexpected_field"] = True

        with self.assertRaises(BaselineValidationError):
            validate_baseline(
                self.baseline,
                self.schema,
                invalid_policy,
                self.policy_bytes,
            )

    def test_resource_environment_value_must_be_allowed(self):
        self.baseline["resources"][0]["tags"]["Environment"] = "test"

        with self.assertRaises(BaselineValidationError):
            self.validate()

    def test_cli_pass_returns_zero_and_machine_readable_output(self):
        with tempfile.TemporaryDirectory() as directory:
            temp = Path(directory)

            baseline_path = temp / "dev.json"
            policy_path = temp / "policy.json"
            schema_path = temp / "schema.json"

            baseline_path.write_text(
                json.dumps(self.baseline),
                encoding="utf-8",
            )
            policy_path.write_bytes(self.policy_bytes)
            schema_path.write_text(
                json.dumps(self.schema),
                encoding="utf-8",
            )

            output = StringIO()

            arguments = [
                "baseline_validator.py",
                "--baseline", str(baseline_path),
                "--schema", str(schema_path),
                "--policy", str(policy_path),
            ]

            with patch.object(sys, "argv", arguments):
                with redirect_stdout(output):
                    exit_code = main()

            result = json.loads(output.getvalue())

            self.assertEqual(exit_code, 0)
            self.assertEqual(result["status"], "PASS")

    def test_cli_validation_error_returns_two(self):
        with tempfile.TemporaryDirectory() as directory:
            temp = Path(directory)

            baseline_path = temp / "dev.json"
            policy_path = temp / "policy.json"
            schema_path = temp / "schema.json"

            invalid_baseline = dict(self.baseline)
            invalid_baseline["policy_sha256"] = "0" * 64

            baseline_path.write_text(
                json.dumps(invalid_baseline),
                encoding="utf-8",
            )
            policy_path.write_bytes(self.policy_bytes)
            schema_path.write_text(
                json.dumps(self.schema),
                encoding="utf-8",
            )

            output = StringIO()

            arguments = [
                "baseline_validator.py",
                "--baseline", str(baseline_path),
                "--schema", str(schema_path),
                "--policy", str(policy_path),
            ]

            with patch.object(sys, "argv", arguments):
                with redirect_stdout(output):
                    exit_code = main()

            result = json.loads(output.getvalue())

            self.assertEqual(exit_code, 2)
            self.assertEqual(result["status"], "ERROR")
            self.assertIn("error", result)

    def test_cli_writes_result_to_output_file(self):
        with tempfile.TemporaryDirectory() as directory:
            temp = Path(directory)

            baseline_path = temp / "dev.json"
            policy_path = temp / "policy.json"
            schema_path = temp / "schema.json"
            output_path = temp / "artifacts" / "result.json"

            baseline_path.write_text(
                json.dumps(self.baseline),
                encoding="utf-8",
            )
            policy_path.write_bytes(self.policy_bytes)
            schema_path.write_text(
                json.dumps(self.schema),
                encoding="utf-8",
            )

            arguments = [
                "baseline_validator.py",
                "--baseline", str(baseline_path),
                "--schema", str(schema_path),
                "--policy", str(policy_path),
                "--output", str(output_path),
            ]

            with patch.object(sys, "argv", arguments):
                exit_code = main()

            result = json.loads(
                output_path.read_text(encoding="utf-8")
            )

            self.assertEqual(exit_code, 0)
            self.assertEqual(result["status"], "PASS")

    def test_policy_object_must_match_exact_policy_bytes(self):
        different_policy = build_policy()
        different_policy["environments"]["dev"]["monthly_budget_usd"] = 101

        different_policy_bytes = (
            json.dumps(different_policy, indent=2) + "\n"
        ).encode("utf-8")

        mismatched_baseline = dict(self.baseline)
        mismatched_baseline["policy_sha256"] = hashlib.sha256(
            different_policy_bytes
        ).hexdigest()

        with self.assertRaisesRegex(
            BaselineValidationError,
            "does not match the exact policy file bytes",
        ):
            validate_baseline(
                mismatched_baseline,
                self.schema,
                self.policy,
                different_policy_bytes,
            )
    def test_baseline_validates_against_production_cost_policy(self):
        policy_path = ROOT / "policies" / "cost-policy.json"
        policy_bytes = policy_path.read_bytes()

        production_policy = json.loads(
            policy_bytes.decode("utf-8-sig")
        )

        baseline = build_baseline(
            production_policy,
            policy_bytes,
        )

        result = validate_baseline(
            baseline,
            self.schema,
            production_policy,
            policy_bytes,
        )

        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["environment"], "dev")
        self.assertEqual(result["policy_version"], "1.0.0")
        self.assertEqual(result["summary"]["resource_count"], 1)
        self.assertEqual(
            result["policy_sha256"],
            hashlib.sha256(policy_bytes).hexdigest(),
        )


if __name__ == "__main__":
    unittest.main()
