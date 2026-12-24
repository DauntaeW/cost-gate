import unittest
from datetime import datetime, timedelta, timezone

from scripts.pricing_integrity import IntegrityError, validate


def policy():
    return {
        "pricing_integrity_policy_version": "1.0.0",
        "estimator": {"name": "infracost", "version": "2.23.0"},
        "maximum_estimate_age_hours": 24,
        "expected_region_by_environment": {"dev": "us-east-1", "staging": "us-east-1", "prod": "us-east-1"},
        "pricing_catalog_timestamp_unavailable": "warn",
    }


def metadata():
    return {
        "metadata_version": "1.0.0",
        "estimate_generated_at": "2026-12-24T12:00:00Z",
        "estimator": {"name": "infracost", "version": "2.23.0"},
        "pricing_region": "us-east-1",
        "pricing_catalog": {"timestamp": None, "freshness": "unverifiable", "reason": "Source timestamp unavailable"},
        "source": {"terraform_plan_format_version": "1.2", "terraform_version": "1.15.8"},
    }


def report():
    return {"estimator": {"name": "infracost", "version": "2.23.0"}}


class PricingIntegrityTests(unittest.TestCase):
    def test_fresh_metadata_passes_and_catalog_is_flagged_unverifiable(self):
        result = validate(policy(), metadata(), report(), "dev", datetime(2026, 12, 24, 12, 5, tzinfo=timezone.utc))
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["estimate_freshness"], "fresh")
        self.assertEqual(result["pricing_catalog_freshness"], "unverifiable")
        self.assertTrue(result["warnings"])

    def test_stale_metadata_rejected(self):
        with self.assertRaisesRegex(IntegrityError, "stale"):
            validate(policy(), metadata(), report(), "dev", datetime(2026, 12, 26, 13, 0, tzinfo=timezone.utc))

    def test_missing_timestamp_rejected(self):
        value = metadata()
        value.pop("estimate_generated_at")
        with self.assertRaisesRegex(IntegrityError, "missing"):
            validate(policy(), value, report(), "dev", datetime(2026, 12, 24, 12, 5, tzinfo=timezone.utc))

    def test_region_mismatch_rejected(self):
        value = metadata()
        value["pricing_region"] = "us-west-2"
        with self.assertRaisesRegex(IntegrityError, "region mismatch"):
            validate(policy(), value, report(), "dev", datetime(2026, 12, 24, 12, 5, tzinfo=timezone.utc))

    def test_estimator_version_mismatch_rejected(self):
        value = metadata()
        value["estimator"]["version"] = "2.22.0"
        with self.assertRaisesRegex(IntegrityError, "Estimator identity"):
            validate(policy(), value, report(), "dev", datetime(2026, 12, 24, 12, 5, tzinfo=timezone.utc))

    def test_naive_timestamp_rejected(self):
        value = metadata()
        value["estimate_generated_at"] = "2026-12-24T12:00:00"
        with self.assertRaisesRegex(IntegrityError, "timezone"):
            validate(policy(), value, report(), "dev", datetime(2026, 12, 24, 12, 5, tzinfo=timezone.utc))

    def test_future_timestamp_rejected(self):
        with self.assertRaisesRegex(IntegrityError, "future"):
            validate(policy(), metadata(), report(), "dev", datetime(2026, 12, 24, 11, 0, tzinfo=timezone.utc))


if __name__ == "__main__":
    unittest.main()
