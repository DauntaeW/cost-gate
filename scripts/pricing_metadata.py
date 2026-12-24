#!/usr/bin/env python3
"""Create explicit pricing-integrity metadata from a Terraform plan and Infracost report."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path


class MetadataError(Exception):
    """Raised when estimation provenance cannot be established."""


def load_object(path: str) -> dict:
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise MetadataError(f"Cannot read valid JSON from {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise MetadataError(f"{path}: expected a JSON object")
    return value


def discover_regions(plan: dict) -> set[str]:
    provider_config = plan.get("configuration", {}).get("provider_config", {})
    if not isinstance(provider_config, dict):
        raise MetadataError("Terraform plan configuration.provider_config is malformed")

    regions = set()

    def visit(node):
        if isinstance(node, dict):
            expressions = node.get("expressions")
            if isinstance(expressions, dict):
                region = expressions.get("region")
                if isinstance(region, dict) and isinstance(region.get("constant_value"), str):
                    regions.add(region["constant_value"])
            for value in node.values():
                visit(value)
        elif isinstance(node, list):
            for value in node:
                visit(value)

    visit(provider_config)
    if not regions:
        raise MetadataError("Unable to determine an explicit AWS provider region from Terraform plan JSON")
    if len(regions) != 1:
        raise MetadataError(f"Terraform plan contains ambiguous provider regions: {sorted(regions)}")
    region = next(iter(regions))
    if not re.fullmatch(r"[a-z]{2}(-gov)?-[a-z]+-[0-9]+", region):
        raise MetadataError(f"Invalid AWS region in Terraform plan: {region!r}")
    return regions


def build_metadata(plan: dict, report: dict) -> dict:
    estimator = report.get("estimator")
    if not isinstance(estimator, dict):
        raise MetadataError("Normalized report is missing estimator identity")
    if estimator.get("name") != "infracost" or estimator.get("version") != "2.23.0":
        raise MetadataError("Normalized report estimator must be Infracost CLI 2.23.0")

    generated_at = datetime.now(timezone.utc).replace(microsecond=0)
    regions = discover_regions(plan)
    return {
        "metadata_version": "1.0.0",
        "estimate_generated_at": generated_at.isoformat().replace("+00:00", "Z"),
        "estimator": {"name": estimator["name"], "version": estimator["version"]},
        "pricing_region": next(iter(regions)),
        "pricing_catalog": {
            "timestamp": None,
            "freshness": "unverifiable",
            "reason": "Infracost CLI JSON does not expose an authoritative AWS pricing-catalog update timestamp."
        },
        "source": {
            "terraform_plan_format_version": plan.get("format_version"),
            "terraform_version": plan.get("terraform_version")
        }
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True)
    parser.add_argument("--report", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    try:
        metadata = build_metadata(load_object(args.plan), load_object(args.report))
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
        print(f"Pricing integrity metadata written: {output}")
        return 0
    except (MetadataError, OSError) as exc:
        print(json.dumps({"status": "ERROR", "error": str(exc)}, indent=2), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
