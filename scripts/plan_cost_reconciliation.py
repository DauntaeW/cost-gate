#!/usr/bin/env python3
"""Reconcile Terraform's proposed managed-resource inventory with Infracost."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


class ReconciliationError(Exception):
    """Raised when plan or estimate evidence is malformed or ambiguous."""


def _object(value: Any, label: str) -> dict:
    if not isinstance(value, dict):
        raise ReconciliationError(f"{label}: expected an object")
    return value


def _list(value: Any, label: str) -> list:
    if not isinstance(value, list):
        raise ReconciliationError(f"{label}: expected an array")
    return value


def _nonempty(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ReconciliationError(f"{label}: expected a non-empty string")
    return value


def load_json(path: str) -> dict:
    try:
        with Path(path).open("r", encoding="utf-8-sig") as stream:
            return _object(json.load(stream), path)
    except FileNotFoundError as exc:
        raise ReconciliationError(f"File not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ReconciliationError(
            f"Invalid JSON in {path}, line {exc.lineno}, column {exc.colno}"
        ) from exc


def discover_plan_resources(plan: dict) -> tuple[dict[str, dict], str]:
    """Read proposed managed resources from planned_values, including child modules."""
    plan = _object(plan, "Terraform plan")
    if not plan:
        raise ReconciliationError("Terraform plan is empty")
    planned_values = _object(plan.get("planned_values"), "planned_values")
    root = _object(planned_values.get("root_module"), "planned_values.root_module")
    if "resources" not in root:
        raise ReconciliationError("planned_values.root_module.resources is missing")
    resources: dict[str, dict] = {}

    def visit(module: dict, label: str) -> None:
        for index, raw in enumerate(_list(module.get("resources", []), f"{label}.resources")):
            resource = _object(raw, f"{label}.resources[{index}]")
            mode = resource.get("mode", "managed")
            if mode == "data":
                continue
            if mode != "managed":
                raise ReconciliationError(
                    f"{label}.resources[{index}]: unsupported Terraform resource mode {mode!r}"
                )
            address = _nonempty(resource.get("address"), f"{label}.resources[{index}].address")
            resource_type = _nonempty(resource.get("type"), f"{address}.type")
            if address in resources:
                raise ReconciliationError(f"Duplicate Terraform resource address: {address}")
            resources[address] = {"address": address, "type": resource_type}

        children = _list(module.get("child_modules", []), f"{label}.child_modules")
        for index, child in enumerate(children):
            visit(
                _object(child, f"{label}.child_modules[{index}]"),
                f"{label}.child_modules[{index}]",
            )

    visit(root, "planned_values.root_module")

    # Validate lifecycle metadata where Terraform provides it. Delete-only resources
    # must not appear in the proposed inventory; replacements remain proposed.
    changes = _list(plan.get("resource_changes"), "resource_changes")
    seen_changes: set[str] = set()
    for index, raw in enumerate(changes):
        change = _object(raw, f"resource_changes[{index}]")
        if change.get("mode", "managed") != "managed":
            continue
        address = _nonempty(change.get("address"), f"resource_changes[{index}].address")
        if address in seen_changes:
            raise ReconciliationError(f"Duplicate Terraform resource change address: {address}")
        seen_changes.add(address)
        change_block = _object(change.get("change"), f"resource_changes[{index}].change")
        actions = _list(change_block.get("actions"), f"resource_changes[{index}].change.actions")
        if not actions or any(not isinstance(action, str) for action in actions):
            raise ReconciliationError(f"{address}: invalid Terraform lifecycle actions")
        delete_only = actions == ["delete"]
        if delete_only and address in resources:
            raise ReconciliationError(
                f"{address}: delete-only resource unexpectedly exists in planned_values"
            )
        if not delete_only and address not in resources:
            # Terraform can omit unchanged resources from resource_changes in some
            # plan representations, but a declared non-delete change must be present.
            raise ReconciliationError(
                f"{address}: non-delete resource change is absent from planned_values"
            )

    region = discover_region(plan)
    return resources, region


def discover_region(plan: dict) -> str:
    configuration = _object(plan.get("configuration"), "configuration")
    provider_config = _object(
        configuration.get("provider_config"),
        "configuration.provider_config",
    )
    regions: set[str] = set()

    def visit(node: Any) -> None:
        if isinstance(node, dict):
            expressions = node.get("expressions")
            if isinstance(expressions, dict):
                region_expr = expressions.get("region")
                if isinstance(region_expr, dict):
                    constant = region_expr.get("constant_value")
                    if isinstance(constant, str) and constant.strip():
                        regions.add(constant)
            for value in node.values():
                visit(value)
        elif isinstance(node, list):
            for value in node:
                visit(value)

    visit(provider_config)
    if not regions:
        raise ReconciliationError(
            "Unable to determine an explicit AWS provider region from Terraform plan JSON"
        )
    if len(regions) != 1:
        raise ReconciliationError(f"Ambiguous Terraform provider regions: {sorted(regions)}")
    region = next(iter(regions))
    if not re.fullmatch(r"[a-z]{2}(?:-gov)?-[a-z]+-[0-9]+", region):
        raise ReconciliationError(f"Invalid AWS region in Terraform plan: {region!r}")
    return region


def reconcile(plan: dict, report: dict, pricing_metadata: dict | None = None,
              expected_region: str | None = None) -> dict:
    planned, plan_region = discover_plan_resources(plan)
    report = _object(report, "normalized report")
    if report.get("report_version") != "1.0.0" or report.get("currency") != "USD":
        raise ReconciliationError("Normalized report must use report version 1.0.0 and USD")
    summary = _object(report.get("summary"), "normalized report.summary")
    if summary.get("reconciled") is not True:
        raise ReconciliationError("Normalized report summary is not reconciled")
    estimated_items = _list(report.get("resources"), "normalized report.resources")
    estimated: dict[str, dict] = {}

    for index, raw in enumerate(estimated_items):
        item = _object(raw, f"normalized report.resources[{index}]")
        address = _nonempty(item.get("address"), f"normalized report.resources[{index}].address")
        resource_type = _nonempty(item.get("type"), f"{address}.type")
        if address in estimated:
            raise ReconciliationError(f"Duplicate Infracost resource address: {address}")
        estimated[address] = item

    missing = sorted(set(planned) - set(estimated))
    extra = sorted(set(estimated) - set(planned))
    type_mismatches = []
    unsupported = []

    for address in sorted(set(planned) & set(estimated)):
        expected_type = planned[address]["type"]
        actual_type = estimated[address]["type"]
        if expected_type != actual_type:
            type_mismatches.append({
                "address": address,
                "planned_type": expected_type,
                "estimated_type": actual_type,
            })
            continue
        item = estimated[address]
        if item.get("is_supported") is not True or item.get("unsupported_pricing") is True:
            unsupported.append({
                "address": address,
                "type": actual_type,
                "monthly_cost_usd": item.get("monthly_cost_usd"),
                "reason": "Infracost marks this resource as unsupported.",
            })

    metadata_region = None
    if pricing_metadata is not None:
        pricing_metadata = _object(pricing_metadata, "pricing metadata")
        metadata_region = _nonempty(
            pricing_metadata.get("pricing_region"),
            "pricing metadata.pricing_region",
        )
        if metadata_region != plan_region:
            raise ReconciliationError(
                f"Pricing region mismatch: plan={plan_region}, metadata={metadata_region}"
            )

    if expected_region is not None and plan_region != expected_region:
        raise ReconciliationError(
            f"Unexpected plan region: expected {expected_region}, received {plan_region}"
        )

    if extra:
        raise ReconciliationError(
            "Infracost contains resources absent from the proposed Terraform inventory: "
            + ", ".join(extra)
        )
    if type_mismatches:
        raise ReconciliationError(
            "Terraform/Infracost resource type mismatch: "
            + "; ".join(
                f"{x['address']} ({x['planned_type']} != {x['estimated_type']})"
                for x in type_mismatches
            )
        )

    status = "DENY" if missing or unsupported else "PASS"
    return {
        "reconciliation_version": "1.0.0",
        "status": status,
        "currency": "USD",
        "terraform_region": plan_region,
        "pricing_region": metadata_region or plan_region,
        "summary": {
            "planned_resource_count": len(planned),
            "estimated_resource_count": len(estimated),
            "matched_resource_count": len(set(planned) & set(estimated)),
            "missing_estimate_count": len(missing),
            "unsupported_resource_count": len(unsupported),
            "extra_estimate_count": len(extra),
        },
        "missing_estimates": [
            {"address": address, "type": planned[address]["type"]}
            for address in missing
        ],
        "unsupported_resources": unsupported,
        "matched_resources": [
            {"address": address, "type": planned[address]["type"]}
            for address in sorted(set(planned) & set(estimated))
            if planned[address]["type"] == estimated[address]["type"]
        ],
        "policy": {
            "missing_estimates": "DENY",
            "unsupported_resources": "DENY",
            "extra_estimates": "ERROR",
            "duplicate_identity": "ERROR",
            "resource_type_mismatch": "ERROR",
            "region_mismatch": "ERROR",
        },
    }


def write_result(result: dict, output: str) -> None:
    serialized = json.dumps(result, indent=2, sort_keys=True) + "\n"
    destination = Path(output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(serialized, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True)
    parser.add_argument("--report", required=True)
    parser.add_argument("--pricing-metadata")
    parser.add_argument("--expected-region")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    try:
        result = reconcile(
            load_json(args.plan),
            load_json(args.report),
            load_json(args.pricing_metadata) if args.pricing_metadata else None,
            args.expected_region,
        )
        write_result(result, args.output)
        print(json.dumps({
            "status": result["status"],
            "planned_resource_count": result["summary"]["planned_resource_count"],
            "estimated_resource_count": result["summary"]["estimated_resource_count"],
            "missing_estimate_count": result["summary"]["missing_estimate_count"],
            "unsupported_resource_count": result["summary"]["unsupported_resource_count"],
        }, sort_keys=True))
        return 0 if result["status"] == "PASS" else 1
    except (ReconciliationError, OSError, TypeError, ValueError) as exc:
        error = {
            "reconciliation_version": "1.0.0",
            "status": "ERROR",
            "error": {"type": type(exc).__name__, "message": str(exc)},
        }
        try:
            write_result(error, args.output)
        except OSError:
            pass
        print(json.dumps(error, indent=2, sort_keys=True), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
