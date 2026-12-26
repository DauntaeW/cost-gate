#!/usr/bin/env python3
"""Validate pricing provenance, estimate age, estimator identity, and AWS region."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path


class IntegrityError(Exception):
    """Raised when pricing provenance cannot be trusted."""


class IntegrityViolation(IntegrityError):
    """Raised when verified metadata violates an enforced pricing policy."""


def load(path: str) -> dict:
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise IntegrityError(f"Cannot load {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise IntegrityError(f"{path}: expected JSON object")
    return value


def parse_timestamp(value: object) -> datetime:
    if not isinstance(value, str) or not value:
        raise IntegrityError("estimate_generated_at is missing")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise IntegrityError("estimate_generated_at must be ISO-8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise IntegrityError("estimate_generated_at must include a timezone")
    return parsed.astimezone(timezone.utc)


def validate(policy: dict, metadata: dict, report: dict, environment: str, now: datetime | None = None) -> dict:
    required = {
        "pricing_integrity_policy_version", "estimator",
        "maximum_estimate_age_hours", "expected_region_by_environment",
        "pricing_catalog_timestamp_unavailable",
    }
    if set(policy) != required:
        raise IntegrityError("Pricing integrity policy has missing or unexpected fields")
    version = policy["pricing_integrity_policy_version"]
    if not isinstance(version, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise IntegrityError("Invalid pricing integrity policy semantic version")
    age_limit = policy["maximum_estimate_age_hours"]
    if isinstance(age_limit, bool) or not isinstance(age_limit, int) or not 1 <= age_limit <= 168:
        raise IntegrityError("maximum_estimate_age_hours must be an integer from 1 to 168")
    if policy["pricing_catalog_timestamp_unavailable"] != "warn":
        raise IntegrityError("Unknown catalog timestamp behavior must be warn")
    expected_estimator = policy["estimator"]
    if expected_estimator != {"name": "infracost", "version": "2.23.0"}:
        raise IntegrityError("Pricing policy must pin Infracost CLI 2.23.0")
    regions = policy["expected_region_by_environment"]
    if set(regions) != {"dev", "staging", "prod"}:
        raise IntegrityError("Expected region policy must define dev, staging, and prod")
    if environment not in regions:
        raise IntegrityError(f"Unknown environment: {environment}")

    if set(metadata) != {"metadata_version", "estimate_generated_at", "estimator", "pricing_region", "pricing_catalog", "source"}:
        raise IntegrityError("Pricing metadata has missing or unexpected fields")
    if metadata.get("metadata_version") != "1.0.0":
        raise IntegrityError("Missing or unsupported pricing metadata version")
    generated = parse_timestamp(metadata.get("estimate_generated_at"))
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        raise IntegrityError("Evaluation clock must be timezone-aware")
    age = current.astimezone(timezone.utc) - generated
    if age < timedelta(minutes=-5):
        raise IntegrityError("Estimate timestamp is in the future beyond allowed clock skew")
    if age > timedelta(hours=age_limit):
        raise IntegrityViolation(f"Estimate is stale: age exceeds {age_limit} hours")

    if set(expected_estimator) != {"name", "version"}:
        raise IntegrityError("Pricing policy estimator contract is malformed")
    report_estimator = report.get("estimator")
    if report_estimator != expected_estimator or metadata.get("estimator") != expected_estimator:
        raise IntegrityError("Estimator identity/version does not match approved Infracost version")

    region = metadata.get("pricing_region")
    if not isinstance(region, str) or not re.fullmatch(r"[a-z]{2}(-gov)?-[a-z]+-[0-9]+", region):
        raise IntegrityError("Pricing region is missing or malformed")
    expected_region = regions[environment]
    if region != expected_region:
        raise IntegrityViolation(f"Pricing region mismatch: expected {expected_region}, received {region}")

    catalog = metadata.get("pricing_catalog")
    if not isinstance(catalog, dict) or set(catalog) != {"timestamp", "freshness", "reason"} or catalog.get("timestamp") is not None or catalog.get("freshness") != "unverifiable":
        raise IntegrityError("Pricing catalog provenance is inconsistent or unsupported")
    if not isinstance(catalog.get("reason"), str) or not catalog["reason"].strip():
        raise IntegrityError("Pricing catalog unverifiable status requires an explanation")

    source = metadata.get("source")
    if not isinstance(source, dict) or set(source) != {"terraform_plan_format_version", "terraform_version"} or not isinstance(source.get("terraform_plan_format_version"), str) or not isinstance(source.get("terraform_version"), str):
        raise IntegrityError("Terraform plan source metadata is incomplete")

    return {
        "pricing_integrity_policy_version": version,
        "status": "PASS",
        "estimate_freshness": "fresh",
        "estimate_generated_at": generated.isoformat().replace("+00:00", "Z"),
        "estimate_age_seconds": max(0, int(age.total_seconds())),
        "maximum_estimate_age_hours": age_limit,
        "estimator": expected_estimator,
        "pricing_region": region,
        "expected_region": expected_region,
        "pricing_catalog_freshness": "unverifiable",
        "warnings": ["Underlying AWS pricing-catalog update timestamp is not exposed by the Infracost CLI JSON contract; catalog freshness cannot be asserted."],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy", required=True)
    parser.add_argument("--metadata", required=True)
    parser.add_argument("--report", required=True)
    parser.add_argument("--environment", required=True)
    parser.add_argument("--output", default="-")
    args = parser.parse_args()
    try:
        result = validate(load(args.policy), load(args.metadata), load(args.report), args.environment)
        code = 0
    except IntegrityViolation as exc:
        result = {"status": "DENY", "violations": [{"policy_id": "COST-PRICING-001", "message": str(exc)}]}
        code = 1
    except (IntegrityError, OSError) as exc:
        result = {"status": "ERROR", "error": {"type": type(exc).__name__, "message": str(exc)}}
        code = 2
    serialized = json.dumps(result, indent=2, sort_keys=True) + "\n"
    try:
        if args.output == "-":
            print(serialized, end="")
        else:
            target = Path(args.output)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(serialized, encoding="utf-8")
    except OSError as exc:
        print(json.dumps({"status": "ERROR", "error": {"type": "OutputError", "message": str(exc)}}, sort_keys=True), file=sys.stderr)
        return 2
    return code


if __name__ == "__main__":
    sys.exit(main())
