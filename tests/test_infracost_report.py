
import unittest

from scripts.infracost_report import ReportError, compare_reports


def make_report(project_id, resources):
    total = sum(
        (int(resource["monthly_cost_usd"]) for resource in resources),
        0,
    )

    return {
        "report_version": "1.0.0",
        "currency": "USD",
        "summary": {
            "total_monthly_cost_usd": str(total),
        },
        "resources": [
            {
                "resource_id": f"{project_id}::{address}",
                "address": address,
                "type": "aws_s3_bucket",
                "tags": {"Environment": "dev"},
                "monthly_cost_usd": str(cost),
            }
            for address, cost in resources
        ],
    }


class CompareReportsTests(unittest.TestCase):

    def test_address_matching_detects_cost_change(self):
        before = make_report(
            "hcl|usage-based",
            [("module.scenario.aws_s3_bucket.this[0]", 8)],
        )

        after = make_report(
            "plan|usage-based-plan-json",
            [("module.scenario.aws_s3_bucket.this[0]", 9)],
        )

        result = compare_reports(
            before,
            after,
            match_by="address",
        )

        self.assertEqual(result["summary"]["monthly_delta_usd"], "1")
        self.assertEqual(len(result["changes"]["changed"]), 1)
        self.assertEqual(result["changes"]["added"], [])
        self.assertEqual(result["changes"]["removed"], [])
        self.assertEqual(
            result["changes"]["changed"][0]["match_key"],
            "module.scenario.aws_s3_bucket.this[0]",
        )

    def test_address_matching_rejects_duplicate_addresses(self):
        before = make_report(
            "hcl|usage-based",
            [
                ("aws_s3_bucket.example", 8),
                ("aws_s3_bucket.example", 9),
            ],
        )

        after = make_report(
            "plan|usage-based-plan-json",
            [("aws_s3_bucket.example", 8)],
        )

        with self.assertRaisesRegex(
            ReportError,
            "duplicate address identity",
        ):
            compare_reports(before, after, match_by="address")

    def test_default_matching_preserves_project_identity(self):
        before = make_report(
            "hcl|usage-based",
            [("aws_s3_bucket.example", 8)],
        )

        after = make_report(
            "plan|usage-based-plan-json",
            [("aws_s3_bucket.example", 8)],
        )

        result = compare_reports(before, after)

        self.assertEqual(len(result["changes"]["added"]), 1)
        self.assertEqual(len(result["changes"]["removed"]), 1)
        self.assertEqual(result["matching_strategy"], "resource_id")


if __name__ == "__main__":
    unittest.main()
