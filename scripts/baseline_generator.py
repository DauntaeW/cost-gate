
#!/usr/bin/env python3
"""Generate trusted Cost Gate environment baselines."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

# Support both package execution (-m scripts.baseline_generator) and direct
# execution (python scripts/baseline_generator.py) from the repository root.
REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from scripts.baseline_validator import (
    BaselineValidationError,
    load_json,
    validate_baseline,
)
from scripts.infracost_report import (
    ReportError,
    validate_normalized_report,
)


SCHEMA_VERSION = "1.0.0"
VALID_ENVIRONMENTS = ("dev", "staging", "prod")
COMMIT_PATTERN = re.compile(r"^[a-f0-9]{40}$")


class BaselineGenerationError(Exception):
    """Raised when a trusted baseline cannot be generated."""


def decimal_string(value: Decimal) -> str:
    """Serialize Decimal values without scientific notation."""

    if not value.is_finite() or value < 0:
        raise BaselineGenerationError(
            "Monthly cost must be finite and non-negative"
        )

    if value == 0:
        return "0"

    result = format(value, "f")

    if "." in result:
        result = result.rstrip("0").rstrip(".")

    return result


def validate_report_metadata(report: dict) -> dict:
    """Validate estimator metadata before baseline generation."""

    estimator = report.get("estimator")

    if not isinstance(estimator, dict):
        raise BaselineGenerationError(
            "Normalized report is missing estimator metadata"
        )

    if estimator.get("name") != "infracost":
        raise BaselineGenerationError(
            "Unsupported estimator; expected infracost"
        )

    version = estimator.get("version")

    if not isinstance(version, str) or not version.strip():
        raise BaselineGenerationError(
            "Estimator version must be a non-empty string"
        )

    return {
        "name": "infracost",
        "version": version,
    }


def generate_baseline(
    report: dict,
    environment: str,
    source_commit: str,
    schema: dict,
    policy: dict,
    policy_bytes: bytes,
    generated_at: str | None = None,
) -> dict:
    """Generate and semantically validate an environment baseline."""

    if environment not in VALID_ENVIRONMENTS:
        raise BaselineGenerationError(
            f"Unsupported environment: {environment!r}"
        )

    if not isinstance(source_commit, str) or not COMMIT_PATTERN.fullmatch(
        source_commit
    ):
        raise BaselineGenerationError(
            "source_commit must be a lowercase 40-character SHA"
        )

    try:
        validate_normalized_report(
            report,
            "normalized Infracost report",
        )
    except ReportError as exc:
        raise BaselineGenerationError(
            f"Normalized report validation failed: {exc}"
        ) from exc

    estimator = validate_report_metadata(report)

    resources = report.get("resources")

    if not isinstance(resources, list):
        raise BaselineGenerationError(
            "Normalized report resources must be an array"
        )

    baseline_resources = []

    for index, resource in enumerate(resources):
        if not isinstance(resource, dict):
            raise BaselineGenerationError(
                f"resources[{index}] must be an object"
            )

        address = resource.get("address", f"resources[{index}]")
        is_supported = resource.get("is_supported")
        unsupported_pricing = resource.get("unsupported_pricing")

        if not isinstance(is_supported, bool):
            raise BaselineGenerationError(
                f"{address}: is_supported must be a boolean"
            )

        if not isinstance(unsupported_pricing, bool):
            raise BaselineGenerationError(
                f"{address}: unsupported_pricing must be a boolean"
            )

        if not is_supported or unsupported_pricing:
            raise BaselineGenerationError(
                f"{address}: unsupported or incomplete pricing cannot be "
                "used to generate a trusted baseline"
            )

        baseline_resources.append({
            "address": resource.get("address"),
            "type": resource.get("type"),
            "monthly_cost_usd": resource.get("monthly_cost_usd"),
            "tags": resource.get("tags"),
        })

    total = Decimal(
        report["summary"]["total_monthly_cost_usd"]
    )

    if generated_at is None:
        generated_at = (
            datetime.now(timezone.utc)
            .isoformat(timespec="seconds")
            .replace("+00:00", "Z")
        )

    baseline = {
        "schema_version": SCHEMA_VERSION,
        "environment": environment,
        "generated_at": generated_at,
        "source_commit": source_commit,
        "policy_version": policy.get("policy_version"),
        "policy_sha256": hashlib.sha256(
            policy_bytes
        ).hexdigest(),
        "currency": report["currency"],
        "monthly_total_usd": decimal_string(total),
        "estimator": estimator,
        "resources": baseline_resources,
    }

    try:
        validate_baseline(
            baseline,
            schema,
            policy,
            policy_bytes,
        )
    except BaselineValidationError as exc:
        raise BaselineGenerationError(
            f"Generated baseline failed validation: {exc}"
        ) from exc

    return baseline


def write_json_atomic(document: dict, output_path: Path) -> None:
    """Write JSON atomically to avoid partial baseline files."""

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    temporary_path = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=output_path.parent,
            prefix=f".{output_path.name}.",
            suffix=".tmp",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)

            json.dump(
                document,
                temporary_file,
                indent=2,
            )

            temporary_file.write("\n")
            temporary_file.flush()
            os.fsync(temporary_file.fileno())

        os.replace(
            temporary_path,
            output_path,
        )

    except OSError:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)

        raise


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Generate a validated Cost Gate baseline."
    )

    parser.add_argument(
        "--report",
        required=True,
        help="Normalized Infracost report JSON.",
    )

    parser.add_argument(
        "--environment",
        required=True,
        choices=VALID_ENVIRONMENTS,
    )

    parser.add_argument(
        "--source-commit",
        required=True,
        help="Full lowercase Git commit SHA.",
    )

    parser.add_argument(
        "--schema",
        default="baselines/baseline.schema.json",
    )

    parser.add_argument(
        "--policy",
        default="policies/cost-policy.json",
    )

    parser.add_argument(
        "--output",
        required=True,
        help="Destination baseline JSON file.",
    )

    parser.add_argument(
        "--generated-at",
        help=(
            "Optional RFC3339 generation timestamp. "
            "Defaults to the current UTC time."
        ),
    )

    return parser


def main() -> int:
    args = build_parser().parse_args()

    try:
        report = load_json(Path(args.report))
        schema = load_json(Path(args.schema))
        policy_path = Path(args.policy)
        policy = load_json(policy_path)
        policy_bytes = policy_path.read_bytes()

        baseline = generate_baseline(
            report=report,
            environment=args.environment,
            source_commit=args.source_commit,
            schema=schema,
            policy=policy,
            policy_bytes=policy_bytes,
            generated_at=args.generated_at,
        )

        write_json_atomic(
            baseline,
            Path(args.output),
        )

        print(json.dumps({
            "status": "PASS",
            "environment": args.environment,
            "output": args.output,
            "resource_count": len(baseline["resources"]),
            "monthly_total_usd": baseline["monthly_total_usd"],
            "policy_version": baseline["policy_version"],
            "policy_sha256": baseline["policy_sha256"],
        }, indent=2))

        return 0

    except (
        BaselineGenerationError,
        BaselineValidationError,
        ReportError,
        OSError,
        KeyError,
        TypeError,
        ValueError,
    ) as exc:
        print(json.dumps({
            "status": "ERROR",
            "error": {
                "type": type(exc).__name__,
                "message": str(exc),
            },
        }, indent=2), file=sys.stderr)

        return 2


if __name__ == "__main__":
    sys.exit(main())
