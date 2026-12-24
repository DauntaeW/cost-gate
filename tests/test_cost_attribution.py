import copy
import unittest
from decimal import Decimal
from scripts.cost_attribution import AttributionError, build_attribution, render_markdown
def policy():
    return {"attribution": {"required_tags": ["Environment", "Owner", "Project"], "environment_tag_values": ["dev", "staging", "prod"]}}
def resource(rid, address, cost, environment="dev", owner="platform", project="cost-gate"):
    return {"resource_id": rid, "address": address, "type": "aws_instance", "tags": {"Environment": environment, "Owner": owner, "Project": project}, "monthly_cost_usd": cost}
def report(resources):
    total = sum((Decimal(x["monthly_cost_usd"]) for x in resources), Decimal("0"))
    return {"report_version": "1.0.0", "currency": "USD", "estimator": {"name": "infracost", "version": "2.23.0"}, "summary": {"resource_count": len(resources), "total_monthly_cost_usd": str(total), "reconciled": True}, "resources": resources}
class CostAttributionTests(unittest.TestCase):
    def test_aggregates_all_dimensions_with_decimal_precision(self):
        source = report([resource("p::a", "aws_instance.a", "10.125", owner="platform", project="alpha"), resource("p::b", "aws_instance.b", "2.375", owner="security", project="beta"), resource("p::c", "aws_instance.c", "0", environment="staging", owner="platform", project="beta")])
        result = build_attribution(policy(), source)
        self.assertEqual(result["summary"]["total_monthly_cost_usd"], "12.5")
        self.assertEqual({x["name"]: x["monthly_cost_usd"] for x in result["dimensions"]["owner"]}, {"platform": "10.125", "security": "2.375"})
        self.assertEqual({x["name"]: x["monthly_cost_usd"] for x in result["dimensions"]["project"]}, {"alpha": "10.125", "beta": "2.375"})
        self.assertEqual({x["name"]: x["monthly_cost_usd"] for x in result["dimensions"]["environment"]}, {"dev": "12.5", "staging": "0"})
    def test_empty_inventory_reconciles_to_zero(self):
        result = build_attribution(policy(), report([]))
        self.assertEqual(result["summary"]["total_monthly_cost_usd"], "0"); self.assertEqual(result["dimensions"]["owner"], [])
    def test_missing_or_blank_required_tag_fails_closed(self):
        source = report([resource("p::a", "aws_instance.a", "1")]); del source["resources"][0]["tags"]["Owner"]
        with self.assertRaisesRegex(AttributionError, "Owner"): build_attribution(policy(), source)
        with self.assertRaises(AttributionError): build_attribution(policy(), report([resource("p::a", "aws_instance.a", "1", owner=" ")]))
    def test_invalid_environment_fails_closed(self):
        with self.assertRaisesRegex(AttributionError, "invalid Environment"): build_attribution(policy(), report([resource("p::a", "aws_instance.a", "1", environment="development")]))
    def test_total_mismatch_is_rejected(self):
        source = report([resource("p::a", "aws_instance.a", "1")]); source["summary"]["total_monthly_cost_usd"] = "2"
        with self.assertRaisesRegex(AttributionError, "does not reconcile"): build_attribution(policy(), source)
    def test_duplicate_resource_identity_is_rejected(self):
        item = resource("p::a", "aws_instance.a", "1")
        with self.assertRaisesRegex(AttributionError, "Duplicate"): build_attribution(policy(), report([item, copy.deepcopy(item)]))
    def test_stable_ordering(self):
        source = report([resource("p::z", "aws_instance.z", "1", owner="zeta"), resource("p::a", "aws_instance.a", "1", owner="Alpha")])
        result = build_attribution(policy(), source)
        self.assertEqual([x["name"] for x in result["dimensions"]["owner"]], ["Alpha", "zeta"]); self.assertEqual([x["resource_id"] for x in result["resources"]], ["p::a", "p::z"])
    def test_markdown_contains_each_dimension(self):
        result = build_attribution(policy(), report([resource("p::a", "aws_instance.a", "3.5")]))
        for label in ("By Environment", "By Owner", "By Project", "$3.50"): self.assertIn(label, render_markdown(result))
if __name__ == "__main__": unittest.main()
