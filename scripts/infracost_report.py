
#!/usr/bin/env python3
"""Normalize and compare Infracost CLI v2 JSON reports."""

from __future__ import annotations

import argparse
import json
import re
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any


REPORT_VERSION = "1.0.0"
DEFAULT_ESTIMATOR_VERSION = "2.23.0"
MAX_MONTHLY_COST_USD = Decimal("1000000000000")

NUMERIC_PATTERN = re.compile(r"^(?:0|[1-9][0-9]*)(?:\.[0-9]+)?$")


class ReportError(Exception):
    """Raised when an Infracost report cannot be trusted."""


def decimal_value(value: Any, field: str) -> Decimal:
    """Parse a non-negative decimal value without floating-point conversion."""
    if not isinstance(value, (str, int, Decimal)):
        raise ReportError(f"{field}: expected a numeric string or integer")

    raw = str(value)

    if not NUMERIC_PATTERN.fullmatch(raw):
        raise ReportError(f"{field}: invalid non-negative decimal value: {raw!r}")

    try:
        result = Decimal(raw)
    except InvalidOperation as exc:
        raise ReportError(f"{field}: invalid decimal value: {raw!r}") from exc

    if not result.is_finite() or result < 0:
        raise ReportError(f"{field}: value must be finite and non-negative")
    if result > MAX_MONTHLY_COST_USD:
        raise ReportError(
            f"{field}: value exceeds the maximum supported USD amount "
            f"({MAX_MONTHLY_COST_USD})"
        )

    return result


def decimal_string(value: Decimal) -> str:
    """Serialize Decimal values consistently without scientific notation."""
    if value == 0:
        return "0"

    result = format(value, "f")

    if "." in result:
        result = result.rstrip("0").rstrip(".")

    return result


def require_object(value: Any, field: str) -> dict:
    if not isinstance(value, dict):
        raise ReportError(f"{field}: expected an object")
    return value


def require_list(value: Any, field: str) -> list:
    if not isinstance(value, list):
        raise ReportError(f"{field}: expected an array")
    return value


def require_string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ReportError(f"{field}: expected a non-empty string")
    return value


def require_boolean(value: Any, field: str) -> bool:
    if not isinstance(value, bool):
        raise ReportError(f"{field}: expected a boolean")
    return value


def load_json(path: Path) -> dict:
    try:
        with path.open("r", encoding="utf-8") as file:
            return require_object(json.load(file), str(path))
    except FileNotFoundError as exc:
        raise ReportError(f"File not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ReportError(
            f"Invalid JSON in {path}, line {exc.lineno}, column {exc.colno}"
        ) from exc


def normalize_component(
    component: Any,
    resource_address: str,
    component_path: str,
) -> dict:
    component = require_object(component, component_path)

    name = require_string(
        component.get("name"),
        f"{component_path}.name",
    )
    unit = require_string(
        component.get("unit"),
        f"{component_path}.unit",
    )

    price = decimal_value(
        component.get("price"),
        f"{component_path}.price",
    )
    quantity = decimal_value(
        component.get("quantity"),
        f"{component_path}.quantity",
    )
    base_cost = decimal_value(
        component.get("base_monthly_cost"),
        f"{component_path}.base_monthly_cost",
    )
    usage_cost = decimal_value(
        component.get("usage_monthly_cost"),
        f"{component_path}.usage_monthly_cost",
    )
    total_cost = decimal_value(
        component.get("total_monthly_cost"),
        f"{component_path}.total_monthly_cost",
    )

    if base_cost + usage_cost != total_cost:
        raise ReportError(
            f"{component_path}: base plus usage cost does not equal total cost"
        )

    usage_based = component.get("usage_based")

    if usage_based is not None and not isinstance(usage_based, bool):
        raise ReportError(
            f"{component_path}.usage_based: expected a boolean"
        )

    return {
        "resource_address": resource_address,
        "component_path": component_path,
        "name": name,
        "unit": unit,
        "price": decimal_string(price),
        "quantity": decimal_string(quantity),
        "base_monthly_cost_usd": decimal_string(base_cost),
        "usage_monthly_cost_usd": decimal_string(usage_cost),
        "total_monthly_cost_usd": decimal_string(total_cost),
        "usage_based": usage_based,
    }


def normalize_resource(resource: Any, project_id: str) -> dict:
    resource = require_object(resource, "resource")

    address = require_string(resource.get("name"), "resource.name")
    resource_type = require_string(resource.get("type"), f"{address}.type")

    is_supported = require_boolean(
        resource.get("is_supported"),
        f"{address}.is_supported",
    )
    is_free = require_boolean(
        resource.get("is_free"),
        f"{address}.is_free",
    )

    tags = resource.get("tags", {})

    if not isinstance(tags, dict):
        raise ReportError(f"{address}.tags: expected an object")

    for key, value in tags.items():
        if not isinstance(key, str) or not key.strip() or not isinstance(value, str):
            raise ReportError(
                f"{address}.tags: tag keys and values must be strings"
            )

    components = []

    def walk(node: dict, node_path: str) -> None:
        node = require_object(node, node_path)

        node_components = node.get("cost_components", [])

        if not isinstance(node_components, list):
            raise ReportError(
                f"{node_path}.cost_components: expected an array"
            )

        for index, component in enumerate(node_components):
            component_path = f"{node_path}.cost_components[{index}]"

            components.append(
                normalize_component(
                    component,
                    address,
                    component_path,
                )
            )

        subresources = node.get("subresources", [])

        if not isinstance(subresources, list):
            raise ReportError(
                f"{node_path}.subresources: expected an array"
            )

        for index, child in enumerate(subresources):
            child = require_object(
                child,
                f"{node_path}.subresources[{index}]",
            )

            child_name = require_string(
                child.get("name"),
                f"{node_path}.subresources[{index}].name",
            )

            walk(
                child,
                f"{node_path}.subresources[{index}].{child_name}",
            )

    walk(resource, address)

    if not components and not is_free:
        raise ReportError(
            f"{address}: no pricing components found for a non-free resource"
        )

    base_total = sum(
        (
            Decimal(component["base_monthly_cost_usd"])
            for component in components
        ),
        Decimal("0"),
    )

    usage_total = sum(
        (
            Decimal(component["usage_monthly_cost_usd"])
            for component in components
        ),
        Decimal("0"),
    )

    monthly_total = base_total + usage_total

    return {
        "resource_id": f"{project_id}::{address}",
        "address": address,
        "type": resource_type,
        "tags": dict(sorted(tags.items())),
        "is_supported": is_supported,
        "is_free": is_free,
        "unsupported_pricing": not is_supported,
        "base_monthly_cost_usd": decimal_string(base_total),
        "usage_monthly_cost_usd": decimal_string(usage_total),
        "monthly_cost_usd": decimal_string(monthly_total),
        "cost_components": components,
    }


def normalize_document(
    document: dict,
    estimator_version: str = DEFAULT_ESTIMATOR_VERSION,
) -> dict:
    document = require_object(document, "Infracost document")

    currency = require_string(document.get("currency"), "currency")

    if currency != "USD":
        raise ReportError(
            f"Unsupported currency {currency!r}; Cost Gate currently requires USD"
        )

    summary = require_object(document.get("summary"), "summary")
    projects = require_list(document.get("projects"), "projects")

    if not projects:
        raise ReportError("Infracost document contains no projects")

    expected_total = decimal_value(
        summary.get("total_monthly_cost"),
        "summary.total_monthly_cost",
    )

    expected_resources = summary.get("resources")

    if not isinstance(expected_resources, int) or isinstance(
        expected_resources, bool
    ):
        raise ReportError("summary.resources: expected an integer")

    resources = []
    seen_ids = set()

    for project_index, project in enumerate(projects):
        project = require_object(project, f"projects[{project_index}]")

        project_name = require_string(
            project.get("project_name"),
            f"projects[{project_index}].project_name",
        )
        project_path = require_string(
            project.get("path"),
            f"projects[{project_index}].path",
        )

        project_id = f"{project_name}|{project_path}"

        project_resources = require_list(
            project.get("resources"),
            f"projects[{project_index}].resources",
        )

        for raw_resource in project_resources:
            normalized = normalize_resource(raw_resource, project_id)

            resource_id = normalized["resource_id"]

            if resource_id in seen_ids:
                raise ReportError(
                    f"Duplicate resource identity detected: {resource_id}"
                )

            seen_ids.add(resource_id)
            resources.append(normalized)

    if len(resources) != expected_resources:
        raise ReportError(
            "Resource count mismatch: "
            f"Infracost summary reports {expected_resources}, "
            f"but {len(resources)} resources were normalized"
        )

    resource_total = sum(
        (Decimal(resource["monthly_cost_usd"]) for resource in resources),
        Decimal("0"),
    )

    if resource_total != expected_total:
        raise ReportError(
            "Cost reconciliation failed: "
            f"resource total is {decimal_string(resource_total)}, "
            f"but Infracost summary is {decimal_string(expected_total)}"
        )

    return {
        "report_version": REPORT_VERSION,
        "currency": currency,
        "estimator": {
            "name": "infracost",
            "version": estimator_version,
        },
        "summary": {
            "resource_count": len(resources),
            "costed_resource_count": sum(
                1 for resource in resources if resource["cost_components"]
            ),
            "total_monthly_cost_usd": decimal_string(expected_total),
            "resource_total_monthly_cost_usd": decimal_string(resource_total),
            "reconciled": True,
        },
        "resources": sorted(
            resources,
            key=lambda resource: resource["resource_id"],
        ),
    }


def validate_normalized_report(report: dict, label: str) -> None:
    report = require_object(report, label)

    if report.get("report_version") != REPORT_VERSION:
        raise ReportError(
            f"{label}: unsupported report version "
            f"{report.get('report_version')!r}"
        )

    if report.get("currency") != "USD":
        raise ReportError(f"{label}: expected USD currency")

    summary = require_object(report.get("summary"), f"{label}.summary")
    resources = require_list(report.get("resources"), f"{label}.resources")

    declared_total = decimal_value(
        summary.get("total_monthly_cost_usd"),
        f"{label}.summary.total_monthly_cost_usd",
    )

    calculated_total = Decimal("0")
    seen_ids = set()

    for index, resource in enumerate(resources):
        resource = require_object(resource, f"{label}.resources[{index}]")

        resource_id = require_string(
            resource.get("resource_id"),
            f"{label}.resources[{index}].resource_id",
        )

        if resource_id in seen_ids:
            raise ReportError(
                f"{label}: duplicate resource identity {resource_id}"
            )

        seen_ids.add(resource_id)

        calculated_total += decimal_value(
            resource.get("monthly_cost_usd"),
            f"{label}.resources[{index}].monthly_cost_usd",
        )

    if calculated_total != declared_total:
        raise ReportError(
            f"{label}: normalized resource totals do not reconcile "
            "with the declared summary total"
        )



def compare_reports(
    before: dict,
    after: dict,
    match_by: str = "resource_id",
) -> dict:
    validate_normalized_report(before, "before report")
    validate_normalized_report(after, "after report")

    if match_by not in {"resource_id", "address"}:
        raise ReportError(
            "match_by must be either 'resource_id' or 'address'"
        )

    def index_resources(report: dict, label: str) -> dict:
        indexed = {}

        for resource in report["resources"]:
            key = require_string(
                resource.get(match_by),
                f"{label}.resource.{match_by}",
            )

            if key in indexed:
                raise ReportError(
                    f"{label}: duplicate {match_by} identity: {key}"
                )

            indexed[key] = resource

        return indexed

    before_resources = index_resources(before, "before report")
    after_resources = index_resources(after, "after report")

    before_total = Decimal(
        before["summary"]["total_monthly_cost_usd"]
    )
    after_total = Decimal(
        after["summary"]["total_monthly_cost_usd"]
    )

    changes = {
        "added": [],
        "removed": [],
        "changed": [],
        "unchanged": [],
    }

    all_keys = sorted(
        set(before_resources) | set(after_resources)
    )

    for key in all_keys:
        old = before_resources.get(key)
        new = after_resources.get(key)

        if old is None:
            changes["added"].append({
                "match_key": key,
                "resource_id": new["resource_id"],
                "address": new["address"],
                "type": new["type"],
                "monthly_cost_usd": new["monthly_cost_usd"],
            })
            continue

        if new is None:
            changes["removed"].append({
                "match_key": key,
                "resource_id": old["resource_id"],
                "address": old["address"],
                "type": old["type"],
                "monthly_cost_usd": old["monthly_cost_usd"],
            })
            continue

        old_cost = Decimal(old["monthly_cost_usd"])
        new_cost = Decimal(new["monthly_cost_usd"])
        delta = new_cost - old_cost
        tags_changed = old["tags"] != new["tags"]

        if delta != 0 or tags_changed:
            changes["changed"].append({
                "match_key": key,
                "before_resource_id": old["resource_id"],
                "after_resource_id": new["resource_id"],
                "address": new["address"],
                "type": new["type"],
                "before_monthly_cost_usd": decimal_string(old_cost),
                "after_monthly_cost_usd": decimal_string(new_cost),
                "monthly_delta_usd": decimal_string(delta),
                "tags_changed": tags_changed,
            })
        else:
            changes["unchanged"].append({
                "match_key": key,
                "resource_id": new["resource_id"],
                "address": new["address"],
                "monthly_cost_usd": decimal_string(new_cost),
            })

    return {
        "comparison_version": REPORT_VERSION,
        "currency": "USD",
        "matching_strategy": match_by,
        "summary": {
            "before_monthly_cost_usd": decimal_string(before_total),
            "after_monthly_cost_usd": decimal_string(after_total),
            "monthly_delta_usd": decimal_string(after_total - before_total),
            "resource_count_before": len(before_resources),
            "resource_count_after": len(after_resources),
        },
        "changes": changes,
    }


def write_json(document: dict, output: str) -> None:
    serialized = json.dumps(document, indent=2, sort_keys=True) + "\n"

    if output == "-":
        print(serialized, end="")
        return

    output_path = Path(output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(serialized, encoding="utf-8")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Normalize and compare Infracost JSON reports."
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    normalize_parser = subparsers.add_parser(
        "normalize",
        help="Normalize a raw Infracost JSON report.",
    )
    normalize_parser.add_argument("input", help="Raw Infracost JSON file.")
    normalize_parser.add_argument(
        "--output",
        default="-",
        help="Output JSON file. Defaults to stdout.",
    )
    normalize_parser.add_argument(
        "--estimator-version",
        default=DEFAULT_ESTIMATOR_VERSION,
        help="Infracost CLI version used to generate the report.",
    )

    compare_parser = subparsers.add_parser(
        "compare",
        help="Compare two normalized Cost Gate reports.",
    )
    compare_parser.add_argument("before", help="Previous normalized report.")
    compare_parser.add_argument("after", help="Proposed normalized report.")
    compare_parser.add_argument(
        "--output",
        default="-",
        help="Output JSON file. Defaults to stdout.",
    )
    compare_parser.add_argument(
        "--match-by",
        choices=("resource_id", "address"),
        default="resource_id",
        help="Resource identity used to match reports.",
    )


    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    try:
        if args.command == "normalize":
            raw_document = load_json(Path(args.input))

            normalized = normalize_document(
                raw_document,
                estimator_version=args.estimator_version,
            )

            write_json(normalized, args.output)

        elif args.command == "compare":
            before = load_json(Path(args.before))
            after = load_json(Path(args.after))

            comparison = compare_reports(
                before,
                after,
                match_by=args.match_by,
            )

            write_json(comparison, args.output)

        return 0

    except ReportError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"ERROR: File operation failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
