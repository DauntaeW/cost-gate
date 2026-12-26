
#!/usr/bin/env python3
"""Validate Cost Gate baseline structure, integrity, and semantics."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

# Allow direct execution from the repository root as well as package imports.
REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import SchemaError, ValidationError

from scripts.cost_policy import PolicyError, validate_policy

class BaselineValidationError(Exception):
    """Raised when a baseline cannot be trusted."""


def load_json(path: Path) -> dict:
    try:
        with path.open("r", encoding="utf-8-sig") as file:
            value = json.load(file, parse_float=Decimal)
    except FileNotFoundError as exc:
        raise BaselineValidationError(
            f"File not found: {path}"
        ) from exc
    except json.JSONDecodeError as exc:
        raise BaselineValidationError(
            f"Invalid JSON in {path}, line {exc.lineno}"
        ) from exc

    if not isinstance(value, dict):
        raise BaselineValidationError(
            f"{path}: expected a JSON object"
        )

    return value


def parse_money(value: Any, field: str) -> Decimal:
    if not isinstance(value, str):
        raise BaselineValidationError(
            f"{field}: expected a decimal string"
        )

    if not re.fullmatch(r"(0|[1-9][0-9]*)(\.[0-9]+)?", value):
        raise BaselineValidationError(
            f"{field}: invalid canonical monetary value"
        )

    try:
        amount = Decimal(value)
    except InvalidOperation as exc:
        raise BaselineValidationError(
            f"{field}: invalid monetary value"
        ) from exc

    if not amount.is_finite() or amount < 0:
        raise BaselineValidationError(
            f"{field}: value must be finite and non-negative"
        )

    return amount


def validate_schema(
    baseline: dict,
    schema: dict,
) -> None:
    try:
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(
            schema,
            format_checker=FormatChecker(),
        )
    except SchemaError as exc:
        raise BaselineValidationError(
            f"Invalid baseline schema: {exc.message}"
        ) from exc

    errors = sorted(
        validator.iter_errors(baseline),
        key=lambda error: list(map(str, error.absolute_path)),
    )

    if errors:
        details = [
            {
                "path": ".".join(map(str, error.absolute_path)) or "$",
                "message": error.message,
            }
            for error in errors
        ]

        raise BaselineValidationError(
            "Baseline schema validation failed: "
            + json.dumps(details, sort_keys=True)
        )


def validate_integrity(
    baseline: dict,
    policy: dict,
    policy_bytes: bytes,
) -> str:
    try:
        policy_from_bytes = json.loads(
            policy_bytes.decode("utf-8-sig"),
            parse_float=Decimal,
        )
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BaselineValidationError(
            "Unable to parse the exact cost policy bytes"
        ) from exc

    if not isinstance(policy_from_bytes, dict):
        raise BaselineValidationError(
            "The exact cost policy bytes must contain a JSON object"
        )

    if policy_from_bytes != policy:
        raise BaselineValidationError(
            "Parsed cost policy does not match the exact policy file bytes"
        )

    try:
        validate_policy(policy)
    except PolicyError as exc:
        raise BaselineValidationError(
            f"Cost policy validation failed: {exc}"
        ) from exc

    baseline_policy_version = baseline["policy_version"]
    current_policy_version = policy["policy_version"]

    if baseline_policy_version != current_policy_version:
        raise BaselineValidationError(
            "Baseline policy_version does not match the current policy"
        )

    policy_sha256 = hashlib.sha256(policy_bytes).hexdigest()

    if baseline["policy_sha256"] != policy_sha256:
        raise BaselineValidationError(
            "Baseline policy_sha256 does not match the exact policy file"
        )

    if baseline["currency"] != policy["currency"]:
        raise BaselineValidationError(
            "Baseline currency does not match the cost policy"
        )

    environment = baseline["environment"]

    if environment not in policy["environments"]:
        raise BaselineValidationError(
            f"Environment {environment!r} is not configured in the policy"
        )

    return policy_sha256

def validate_resources(
    baseline: dict,
    policy: dict,
) -> dict:
    environment = baseline["environment"]
    required_tags = policy["attribution"]["required_tags"]
    allowed_environments = policy["attribution"][
        "environment_tag_values"
    ]

    resources = baseline["resources"]
    seen_addresses = set()
    calculated_total = Decimal("0")

    for index, resource in enumerate(resources):
        field = f"resources[{index}]"
        address = resource["address"]

        if address in seen_addresses:
            raise BaselineValidationError(
                f"Duplicate Terraform resource address: {address}"
            )

        seen_addresses.add(address)

        cost = parse_money(
            resource["monthly_cost_usd"],
            f"{field}.monthly_cost_usd",
        )

        tags = resource["tags"]

        for tag in required_tags:
            value = tags.get(tag)

            if not isinstance(value, str) or not value.strip():
                raise BaselineValidationError(
                    f"{address}: missing or empty required tag {tag}"
                )

        tagged_environment = tags["Environment"]

        if tagged_environment not in allowed_environments:
            raise BaselineValidationError(
                f"{address}: invalid Environment tag value "
                f"{tagged_environment!r}"
            )

        if tagged_environment != environment:
            raise BaselineValidationError(
                f"{address}: Environment tag does not match "
                f"baseline environment {environment!r}"
            )

        calculated_total += cost

    declared_total = parse_money(
        baseline["monthly_total_usd"],
        "monthly_total_usd",
    )

    if calculated_total != declared_total:
        raise BaselineValidationError(
            "Baseline total does not reconcile with resource costs: "
            f"declared={declared_total}, calculated={calculated_total}"
        )

    return {
        "resource_count": len(resources),
        "monthly_total_usd": str(calculated_total),
        "environment": environment,
    }


def validate_baseline(
    baseline: dict,
    schema: dict,
    policy: dict,
    policy_bytes: bytes,
) -> dict:
    validate_schema(baseline, schema)

    policy_sha256 = validate_integrity(
        baseline,
        policy,
        policy_bytes,
    )

    summary = validate_resources(baseline, policy)

    return {
        "validation_version": "1.0.0",
        "status": "PASS",
        "environment": summary["environment"],
        "policy_version": baseline["policy_version"],
        "policy_sha256": policy_sha256,
        "summary": summary,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Validate Cost Gate baseline integrity."
    )

    parser.add_argument("--baseline", required=True)
    parser.add_argument(
        "--schema",
        default="baselines/baseline.schema.json",
    )
    parser.add_argument(
        "--policy",
        default="policies/cost-policy.json",
    )
    parser.add_argument("--output", default="-")

    return parser


def main() -> int:
    args = build_parser().parse_args()

    try:
        baseline_path = Path(args.baseline)
        schema_path = Path(args.schema)
        policy_path = Path(args.policy)

        baseline = load_json(baseline_path)
        schema = load_json(schema_path)
        policy = load_json(policy_path)

        result = validate_baseline(
            baseline,
            schema,
            policy,
            policy_path.read_bytes(),
        )

        exit_code = 0

    except (
        BaselineValidationError,
        PolicyError,
        OSError,
    ) as exc:
        result = {
            "validation_version": "1.0.0",
            "status": "ERROR",
            "error": {
                "type": type(exc).__name__,
                "message": str(exc),
            },
        }
        exit_code = 2

    serialized = json.dumps(result, indent=2, sort_keys=True, default=str) + "\n"

    try:
        if args.output == "-":
            print(serialized, end="")
        else:
            output = Path(args.output)
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(serialized, encoding="utf-8")

    except OSError as exc:
        output_error = {
            "validation_version": "1.0.0",
            "status": "ERROR",
            "error": {
                "type": "OutputError",
                "message": str(exc),
            },
        }

        print(
            json.dumps(output_error, indent=2, sort_keys=True),
            file=sys.stderr,
        )
        return 2

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
