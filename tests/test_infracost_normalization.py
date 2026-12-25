
import unittest

from scripts.infracost_report import ReportError, normalize_document


def make_component(
    name="Storage",
    base="5",
    usage="2",
):
    return {
        "name": name,
        "unit": "GB",
        "price": "1",
        "quantity": "5",
        "base_monthly_cost": base,
        "usage_monthly_cost": usage,
        "total_monthly_cost": str(
            __import__("decimal").Decimal(base)
            + __import__("decimal").Decimal(usage)
        ),
        "usage_based": True,
    }


def make_resource(
    components=None,
    subresources=None,
    is_free=False,
):
    return {
        "name": "aws_s3_bucket.example",
        "type": "aws_s3_bucket",
        "is_supported": True,
        "is_free": is_free,
        "tags": {
            "Environment": "dev",
            "Owner": "platform",
        },
        "cost_components": components or [],
        "subresources": subresources or [],
    }


def make_document(resources, total, currency="USD"):
    return {
        "currency": currency,
        "summary": {
            "resources": len(resources),
            "costed_resources": sum(
                1
                for resource in resources
                if resource.get("cost_components")
                or resource.get("subresources")
            ),
            "total_monthly_cost": str(total),
        },
        "projects": [
            {
                "project_name": "normalization-tests",
                "path": "tests/fixtures/terraform/normalization",
                "resources": resources,
            }
        ],
    }


class NormalizeDocumentTests(unittest.TestCase):

    def test_component_aggregation_includes_base_and_usage_costs(self):
        resource = make_resource(
            components=[
                make_component(base="5", usage="2"),
            ]
        )

        result = normalize_document(
            make_document([resource], total="7")
        )

        normalized = result["resources"][0]

        self.assertEqual(
            normalized["base_monthly_cost_usd"],
            "5",
        )
        self.assertEqual(
            normalized["usage_monthly_cost_usd"],
            "2",
        )
        self.assertEqual(
            normalized["monthly_cost_usd"],
            "7",
        )

    def test_nested_subresources_are_counted_exactly_once(self):
        resource = make_resource(
            components=[
                make_component(
                    name="Parent storage",
                    base="3",
                    usage="0",
                ),
            ],
            subresources=[
                {
                    "name": "replication",
                    "cost_components": [
                        make_component(
                            name="Replication",
                            base="2",
                            usage="0",
                        ),
                    ],
                    "subresources": [],
                },
            ],
        )

        result = normalize_document(
            make_document([resource], total="5")
        )

        normalized = result["resources"][0]

        self.assertEqual(
            normalized["monthly_cost_usd"],
            "5",
        )
        self.assertEqual(
            normalized["base_monthly_cost_usd"],
            "5",
        )
        self.assertEqual(
            len(normalized["cost_components"]),
            2,
        )

    def test_genuinely_free_resource_normalizes_to_zero(self):
        resource = make_resource(
            is_free=True,
        )

        result = normalize_document(
            make_document([resource], total="0")
        )

        normalized = result["resources"][0]

        self.assertEqual(
            normalized["monthly_cost_usd"],
            "0",
        )
        self.assertEqual(
            normalized["base_monthly_cost_usd"],
            "0",
        )
        self.assertEqual(
            normalized["usage_monthly_cost_usd"],
            "0",
        )
        self.assertTrue(normalized["is_free"])

    def test_summary_mismatch_is_rejected(self):
        resource = make_resource(
            components=[
                make_component(base="5", usage="0"),
            ]
        )

        document = make_document(
            [resource],
            total="10",
        )

        with self.assertRaisesRegex(
            ReportError,
            "Cost reconciliation failed",
        ):
            normalize_document(document)

    def test_non_free_resource_without_pricing_is_rejected(self):
        resource = make_resource(
            components=[],
            subresources=[],
            is_free=False,
        )

        with self.assertRaisesRegex(
            ReportError,
            "no pricing components found",
        ):
            normalize_document(
                make_document([resource], total="0")
            )

    def test_invalid_component_values_are_rejected(self):
        invalid_values = [
            "-1",
            "1.2.3",
            "not-a-number",
        ]

        cost_fields = [
            "price",
            "quantity",
            "base_monthly_cost",
            "usage_monthly_cost",
            "total_monthly_cost",
        ]

        for field in cost_fields:
            for invalid_value in invalid_values:
                with self.subTest(
                    field=field,
                    invalid_value=invalid_value,
                ):
                    component = make_component()
                    component[field] = invalid_value

                    resource = make_resource(
                        components=[component],
                    )

                    with self.assertRaises(ReportError):
                        normalize_document(
                            make_document([resource], total="7")
                        )

    def test_unsupported_currency_is_rejected(self):
        resource = make_resource(
            components=[
                make_component(base="5", usage="0"),
            ]
        )

        document = make_document(
            [resource],
            total="5",
            currency="EUR",
        )

        with self.assertRaisesRegex(
            ReportError,
            "Unsupported currency",
        ):
            normalize_document(document)



    def test_excessively_large_cost_is_rejected(self):
        component = make_component(base="1000000000000.01", usage="0")
        resource = make_resource(components=[component])
        with self.assertRaisesRegex(ReportError, "maximum supported USD amount"):
            normalize_document(make_document([resource], total="1000000000000.01"))

    def test_empty_and_non_string_tag_keys_or_values_are_rejected(self):
        for tags in ({"": "value"}, {"Environment": ["dev"]}):
            resource = make_resource(components=[make_component(base="5", usage="0")])
            resource["tags"] = tags
            with self.subTest(tags=tags), self.assertRaises(ReportError):
                normalize_document(make_document([resource], total="5"))


if __name__ == "__main__":
    unittest.main()
