import unittest
from scripts.baseline_report import BaselineReportError, baseline_to_report

def baseline():
    return {
        "schema_version": "1.0.0", "environment": "dev", "currency": "USD",
        "monthly_total_usd": "12.50",
        "estimator": {"name": "infracost", "version": "2.23.0"},
        "resources": [{
            "address": "aws_instance.app", "type": "aws_instance",
            "monthly_cost_usd": "12.50",
            "tags": {"Environment": "dev", "Owner": "platform", "Project": "demo"}
        }]
    }

class BaselineReportTests(unittest.TestCase):
    def test_converts_report(self):
        report = baseline_to_report(baseline())
        self.assertEqual(report["summary"]["total_monthly_cost_usd"], "12.50")
        self.assertEqual(report["resources"][0]["base_monthly_cost_usd"], "12.50")
        self.assertEqual(report["resources"][0]["usage_monthly_cost_usd"], "0")
        self.assertTrue(report["summary"]["reconciled"])

    def test_empty_zero_baseline(self):
        data = baseline()
        data["resources"] = []
        data["monthly_total_usd"] = "0"
        self.assertEqual(baseline_to_report(data)["summary"]["resource_count"], 0)

    def test_duplicate_address_rejected(self):
        data = baseline()
        data["resources"].append(dict(data["resources"][0]))
        data["monthly_total_usd"] = "25"
        with self.assertRaises(BaselineReportError):
            baseline_to_report(data)

    def test_total_mismatch_rejected(self):
        data = baseline()
        data["monthly_total_usd"] = "13"
        with self.assertRaisesRegex(BaselineReportError, "does not reconcile"):
            baseline_to_report(data)

    def test_negative_cost_rejected(self):
        data = baseline()
        data["resources"][0]["monthly_cost_usd"] = "-1"
        with self.assertRaises(BaselineReportError):
            baseline_to_report(data)

if __name__ == "__main__":
    unittest.main()
