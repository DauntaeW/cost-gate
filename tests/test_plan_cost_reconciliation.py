import unittest

from scripts.plan_cost_reconciliation import ReconciliationError, reconcile


def make_plan(resources=None, changes=None, region="us-east-1"):
    resources = resources if resources is not None else [
        {"address": "aws_instance.app", "mode": "managed", "type": "aws_instance", "values": {}}
    ]
    changes = changes if changes is not None else [
        {
            "address": item["address"],
            "mode": item.get("mode", "managed"),
            "change": {"actions": ["no-op"]},
        }
        for item in resources
    ]
    return {
        "planned_values": {"root_module": {"resources": resources, "child_modules": []}},
        "resource_changes": changes,
        "configuration": {"provider_config": {
            "aws": {"expressions": {"region": {"constant_value": region}}}
        }},
    }


def make_report(resources=None):
    resources = resources if resources is not None else [{
        "resource_id": "project::aws_instance.app",
        "address": "aws_instance.app",
        "type": "aws_instance",
        "is_supported": True,
        "unsupported_pricing": False,
        "monthly_cost_usd": "8.39",
    }]
    return {
        "report_version": "1.0.0",
        "currency": "USD",
        "summary": {"reconciled": True},
        "resources": resources,
    }


class ReconciliationTests(unittest.TestCase):
    def test_fully_reconciled_inventory_passes(self):
        result = reconcile(make_plan(), make_report(), {"pricing_region": "us-east-1"})
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["summary"]["matched_resource_count"], 1)

    def test_missing_estimate_is_denied(self):
        plan = make_plan(resources=[
            {"address": "aws_instance.app", "mode": "managed", "type": "aws_instance"},
            {"address": "aws_s3_bucket.logs", "mode": "managed", "type": "aws_s3_bucket"},
        ])
        report = make_report()
        result = reconcile(plan, report)
        self.assertEqual(result["status"], "DENY")
        self.assertEqual(result["missing_estimates"][0]["address"], "aws_s3_bucket.logs")

    def test_unsupported_resource_is_identified_and_denied(self):
        item = make_report()["resources"][0]
        item["is_supported"] = False
        item["unsupported_pricing"] = True
        result = reconcile(make_plan(), make_report([item]))
        self.assertEqual(result["status"], "DENY")
        self.assertEqual(result["unsupported_resources"][0]["address"], "aws_instance.app")

    def test_extra_estimate_is_error(self):
        extra = {
            "resource_id": "p::aws_s3_bucket.orphan",
            "address": "aws_s3_bucket.orphan",
            "type": "aws_s3_bucket",
            "is_supported": True,
            "unsupported_pricing": False,
            "monthly_cost_usd": "1",
        }
        with self.assertRaisesRegex(ReconciliationError, "absent from"):
            reconcile(make_plan(), make_report(make_report()["resources"] + [extra]))

    def test_duplicate_plan_identity_is_error(self):
        resource = {"address": "aws_instance.app", "mode": "managed", "type": "aws_instance"}
        with self.assertRaisesRegex(ReconciliationError, "Duplicate Terraform resource address"):
            reconcile(make_plan(resources=[resource, dict(resource)]), make_report())

    def test_duplicate_estimate_identity_is_error(self):
        item = make_report()["resources"][0]
        with self.assertRaisesRegex(ReconciliationError, "Duplicate Infracost resource address"):
            reconcile(make_plan(), make_report([item, dict(item)]))

    def test_type_mismatch_is_error(self):
        item = make_report()["resources"][0]
        item["type"] = "aws_s3_bucket"
        with self.assertRaisesRegex(ReconciliationError, "type mismatch"):
            reconcile(make_plan(), make_report([item]))

    def test_delete_only_resource_is_not_expected(self):
        plan = make_plan(resources=[], changes=[
            {"address": "aws_instance.old", "mode": "managed", "change": {"actions": ["delete"]}}
        ])
        result = reconcile(plan, make_report([]))
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["summary"]["planned_resource_count"], 0)

    def test_replacement_remains_in_proposed_inventory(self):
        resource = {"address": "aws_instance.app", "mode": "managed", "type": "aws_instance"}
        plan = make_plan(resources=[resource], changes=[
            {"address": "aws_instance.app", "mode": "managed",
             "change": {"actions": ["delete", "create"]}}
        ])
        self.assertEqual(reconcile(plan, make_report())["status"], "PASS")

    def test_data_sources_are_excluded(self):
        data = {"address": "data.aws_region.current", "mode": "data", "type": "aws_region"}
        result = reconcile(make_plan(resources=[data]), make_report([]))
        self.assertEqual(result["status"], "PASS")

    def test_region_mismatch_is_error(self):
        with self.assertRaisesRegex(ReconciliationError, "Pricing region mismatch"):
            reconcile(make_plan(), make_report(), {"pricing_region": "us-west-2"})

    def test_expected_region_mismatch_is_error(self):
        with self.assertRaisesRegex(ReconciliationError, "Unexpected plan region"):
            reconcile(make_plan(), make_report(), expected_region="us-west-2")

    def test_unreconciled_report_is_error(self):
        report = make_report()
        report["summary"]["reconciled"] = False
        with self.assertRaisesRegex(ReconciliationError, "not reconciled"):
            reconcile(make_plan(), report)

    def test_ambiguous_regions_are_error(self):
        plan = make_plan()
        plan["configuration"]["provider_config"]["aws2"] = {
            "expressions": {"region": {"constant_value": "us-west-2"}}
        }
        with self.assertRaisesRegex(ReconciliationError, "Ambiguous"):
            reconcile(plan, make_report())



    def test_missing_plan_resource_array_is_error(self):
        plan = make_plan()
        del plan["planned_values"]["root_module"]["resources"]
        with self.assertRaisesRegex(ReconciliationError, "resources is missing"):
            reconcile(plan, make_report())

    def test_missing_resource_changes_array_is_error(self):
        plan = make_plan()
        del plan["resource_changes"]
        with self.assertRaisesRegex(ReconciliationError, "resource_changes"):
            reconcile(plan, make_report())

    def test_missing_provider_configuration_is_error(self):
        plan = make_plan()
        del plan["configuration"]
        with self.assertRaisesRegex(ReconciliationError, "configuration"):
            reconcile(plan, make_report())

    def test_invalid_region_is_error(self):
        plan = make_plan(region="not-a-region")
        with self.assertRaisesRegex(ReconciliationError, "Invalid AWS region"):
            reconcile(plan, make_report())

    def test_duplicate_resource_change_address_is_error(self):
        plan = make_plan()
        plan["resource_changes"].append(dict(plan["resource_changes"][0]))
        with self.assertRaisesRegex(ReconciliationError, "Duplicate Terraform resource change"):
            reconcile(plan, make_report())


if __name__ == "__main__":
    unittest.main()
