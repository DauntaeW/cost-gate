#!/usr/bin/env python3
"""Convert a validated Cost Gate baseline into the normalized report contract."""
from __future__ import annotations
import argparse
import json
import sys
from decimal import Decimal
from pathlib import Path

class BaselineReportError(Exception):
    """Raised when a baseline cannot be converted safely."""

def baseline_to_report(baseline: dict) -> dict:
    if not isinstance(baseline, dict):
        raise BaselineReportError("Baseline must be an object")
    if baseline.get("schema_version") != "1.0.0" or baseline.get("currency") != "USD":
        raise BaselineReportError("Unsupported baseline schema version or currency")
    if baseline.get("environment") not in {"dev", "staging", "prod"}:
        raise BaselineReportError("Unsupported baseline environment")
    estimator = baseline.get("estimator")
    resources = baseline.get("resources")
    if not isinstance(estimator, dict) or not isinstance(resources, list):
        raise BaselineReportError("Invalid estimator metadata or resources")
    converted = []
    addresses = set()
    total = Decimal("0")
    for index, resource in enumerate(resources):
        if not isinstance(resource, dict):
            raise BaselineReportError(f"resources[{index}] must be an object")
        address = resource.get("address")
        rtype = resource.get("type")
        cost_text = resource.get("monthly_cost_usd")
        tags = resource.get("tags")
        if not isinstance(address, str) or not address.strip() or address in addresses:
            raise BaselineReportError(f"Invalid or duplicate resource address: {address}")
        addresses.add(address)
        if not isinstance(rtype, str) or not rtype.strip():
            raise BaselineReportError(f"{address}: invalid resource type")
        if not isinstance(cost_text, str):
            raise BaselineReportError(f"{address}: cost must be a decimal string")
        try:
            cost = Decimal(cost_text)
        except Exception as exc:
            raise BaselineReportError(f"{address}: invalid cost") from exc
        if not cost.is_finite() or cost < 0:
            raise BaselineReportError(f"{address}: cost must be finite and non-negative")
        if not isinstance(tags, dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in tags.items()):
            raise BaselineReportError(f"{address}: invalid tags")
        total += cost
        converted.append({
            "resource_id": f"trusted-baseline::{address}",
            "address": address,
            "type": rtype,
            "tags": dict(sorted(tags.items())),
            "is_supported": True,
            "is_free": cost == 0,
            "unsupported_pricing": False,
            "base_monthly_cost_usd": cost_text,
            "usage_monthly_cost_usd": "0",
            "monthly_cost_usd": cost_text,
            "cost_components": [],
        })
    try:
        declared = Decimal(baseline["monthly_total_usd"])
    except Exception as exc:
        raise BaselineReportError("Invalid baseline monthly total") from exc
    if not declared.is_finite() or declared != total:
        raise BaselineReportError("Baseline monthly total does not reconcile with resources")
    return {
        "report_version": "1.0.0",
        "currency": "USD",
        "estimator": {"name": estimator.get("name"), "version": estimator.get("version")},
        "summary": {
            "resource_count": len(converted),
            "costed_resource_count": 0,
            "total_monthly_cost_usd": format(total, "f"),
            "resource_total_monthly_cost_usd": format(total, "f"),
            "reconciled": True,
        },
        "resources": sorted(converted, key=lambda item: item["resource_id"]),
    }

def main() -> int:
    parser = argparse.ArgumentParser(description="Convert trusted baseline to normalized report")
    parser.add_argument("--baseline", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    try:
        with Path(args.baseline).open("r", encoding="utf-8-sig") as stream:
            baseline = json.load(stream, parse_float=Decimal)
        report = baseline_to_report(baseline)
        destination = Path(args.output)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(report, indent=2) + "\\n", encoding="utf-8")
        print(json.dumps({"status": "PASS", "environment": baseline["environment"], "resource_count": report["summary"]["resource_count"], "monthly_total_usd": report["summary"]["total_monthly_cost_usd"]}, indent=2))
        return 0
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError, BaselineReportError) as exc:
        print(json.dumps({"status": "ERROR", "error": {"type": type(exc).__name__, "message": str(exc)}}, indent=2), file=sys.stderr)
        return 2

if __name__ == "__main__":
    sys.exit(main())
