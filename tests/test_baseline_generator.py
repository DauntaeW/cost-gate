"""Integration tests for the baseline generation CLI.

These tests exercise the public CLI contract so they verify argument parsing,
exit codes, generated JSON, and integration with the production validator.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
GENERATOR = ROOT / "scripts" / "baseline_generator.py"
VALIDATOR = ROOT / "scripts" / "baseline_validator.py"
SCHEMA = ROOT / "baselines" / "baseline.schema.json"
POLICY = ROOT / "policies" / "cost-policy.json"


def policy_document() -> dict:
    return json.loads(POLICY.read_text(encoding="utf-8-sig"))


def normalized_report(resources: list[dict], total: str) -> dict:
    return {
        "report_version": "1.0.0",
        "currency": "USD",
        "estimator": {"name": "infracost", "version": "2.23.0"},
        "summary": {
            "resource_count": len(resources),
            "costed_resource_count": len(resources),
            "total_monthly_cost_usd": total,
            "resource_total_monthly_cost_usd": total,
            "reconciled": True,
        },
        "resources": resources,
    }


def resource(
    address: str = "aws_instance.app",
    cost: str = "15.98",
    environment: str = "dev",
    resource_type: str = "aws_instance",
) -> dict:
    return {
        "resource_id": f"fixture::{address}",
        "address": address,
        "type": resource_type,
        "tags": {
            "Environment": environment,
            "Owner": "platform-engineering",
            "Project": "cost-gate",
        },
        "is_supported": True,
        "is_free": False,
        "unsupported_pricing": False,
        "base_monthly_cost_usd": cost,
        "usage_monthly_cost_usd": "0",
        "monthly_cost_usd": cost,
        "cost_components": [],
    }


class BaselineGeneratorCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self.report_path = self.directory / "normalized.json"
        self.output_path = self.directory / "baseline.json"
        self.commit = "a" * 40

    def tearDown(self) -> None:
        self.temp.cleanup()

    def write_report(self, report: dict) -> None:
        self.report_path.write_text(json.dumps(report), encoding="utf-8")

    def run_generator(self, report_path: Path | None = None, extra: list[str] | None = None):
        command = [
            sys.executable,
            str(GENERATOR),
            "--report", str(report_path or self.report_path),
            "--schema", str(SCHEMA),
            "--policy", str(POLICY),
            "--environment", "dev",
            "--source-commit", self.commit,
            "--output", str(self.output_path),
        ]
        if extra:
            command.extend(extra)
        return subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)

    def test_valid_report_generates_schema_conforming_baseline(self) -> None:
        self.write_report(normalized_report([resource()], "15.98"))
        result = self.run_generator()
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        baseline = json.loads(self.output_path.read_text(encoding="utf-8"))
        self.assertEqual(baseline["environment"], "dev")
        self.assertEqual(baseline["source_commit"], self.commit)
        self.assertEqual(baseline["monthly_total_usd"], "15.98")
        self.assertEqual(baseline["resources"][0]["address"], "aws_instance.app")
        self.assertEqual(baseline["estimator"], {"name": "infracost", "version": "2.23.0"})

    def test_multiple_resources_are_reconciled(self) -> None:
        resources = [
            resource("aws_instance.app", "15.98"),
            resource("aws_s3_bucket.assets", "2.25", resource_type="aws_s3_bucket"),
        ]
        self.write_report(normalized_report(resources, "18.23"))
        result = self.run_generator()
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        baseline = json.loads(self.output_path.read_text(encoding="utf-8"))
        self.assertEqual(len(baseline["resources"]), 2)
        self.assertEqual(baseline["monthly_total_usd"], "18.23")

    def test_empty_zero_cost_inventory_is_valid(self) -> None:
        self.write_report(normalized_report([], "0"))
        result = self.run_generator()
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        baseline = json.loads(self.output_path.read_text(encoding="utf-8"))
        self.assertEqual(baseline["resources"], [])
        self.assertEqual(baseline["monthly_total_usd"], "0")

    def test_environment_mismatch_fails_closed(self) -> None:
        self.write_report(normalized_report([resource(environment="prod")], "15.98"))
        result = self.run_generator()
        self.assertEqual(result.returncode, 2)
        self.assertFalse(self.output_path.exists())

    def test_missing_attribution_fails_closed(self) -> None:
        item = resource()
        del item["tags"]["Owner"]
        self.write_report(normalized_report([item], "15.98"))
        result = self.run_generator()
        self.assertEqual(result.returncode, 2)
        self.assertFalse(self.output_path.exists())

    def test_duplicate_addresses_fail_closed(self) -> None:
        items = [resource(), resource()]
        self.write_report(normalized_report(items, "31.96"))
        result = self.run_generator()
        self.assertEqual(result.returncode, 2)
        self.assertFalse(self.output_path.exists())

    def test_report_total_mismatch_fails_closed(self) -> None:
        self.write_report(normalized_report([resource()], "15.99"))
        result = self.run_generator()
        self.assertEqual(result.returncode, 2)
        self.assertFalse(self.output_path.exists())

    def test_unsupported_pricing_fails_closed(self) -> None:
        item = resource()
        item["is_supported"] = False
        item["unsupported_pricing"] = True
        self.write_report(normalized_report([item], "15.98"))
        result = self.run_generator()
        self.assertEqual(result.returncode, 2)
        self.assertFalse(self.output_path.exists())

    def test_invalid_source_commit_fails_closed(self) -> None:
        self.write_report(normalized_report([resource()], "15.98"))
        result = self.run_generator(extra=["--source-commit", "not-a-sha"])
        self.assertEqual(result.returncode, 2)
        self.assertFalse(self.output_path.exists())

    def test_generated_baseline_passes_production_validator(self) -> None:
        self.write_report(normalized_report([resource()], "15.98"))
        generated = self.run_generator()
        self.assertEqual(generated.returncode, 0, generated.stderr or generated.stdout)

        validation = subprocess.run(
            [
                sys.executable,
                str(VALIDATOR),
                "--baseline", str(self.output_path),
                "--schema", str(SCHEMA),
                "--policy", str(POLICY),
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(validation.returncode, 0, validation.stderr or validation.stdout)
        result = json.loads(validation.stdout)
        self.assertEqual(result["status"], "PASS")

    def test_policy_hash_is_for_exact_policy_bytes(self) -> None:
        self.write_report(normalized_report([resource()], "15.98"))
        generated = self.run_generator()
        self.assertEqual(generated.returncode, 0, generated.stderr or generated.stdout)
        baseline = json.loads(self.output_path.read_text(encoding="utf-8"))
        expected = hashlib.sha256(POLICY.read_bytes()).hexdigest()
        self.assertEqual(baseline["policy_sha256"], expected)

    def test_timestamp_override_is_accepted(self) -> None:
        self.write_report(normalized_report([resource()], "15.98"))
        timestamp = "2026-12-22T20:00:00Z"
        result = self.run_generator(extra=["--generated-at", timestamp])
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        baseline = json.loads(self.output_path.read_text(encoding="utf-8"))
        self.assertEqual(baseline["generated_at"], timestamp)


if __name__ == "__main__":
    unittest.main()
