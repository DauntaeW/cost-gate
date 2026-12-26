
#!/usr/bin/env python3
"""Evaluate normalized Infracost reports against Cost Gate policies."""

from __future__ import annotations

import argparse
import json
import hashlib
import re
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any


MAX_MONTHLY_COST_USD = Decimal("1000000000000")
SEMVER_PATTERN = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"


class PolicyError(Exception):
    """Raised when policy evaluation cannot be trusted."""


def parse_cost(value: Any, field: str) -> Decimal:
    if isinstance(value, bool) or not isinstance(
        value, (str, int, float, Decimal)
    ):
        raise PolicyError(f"{field}: expected a numeric value")

    try:
        result = Decimal(str(value))
    except InvalidOperation as exc:
        raise PolicyError(f"{field}: invalid numeric value") from exc

    if not result.is_finite() or result < 0:
        raise PolicyError(f"{field}: value must be finite and non-negative")
    if result > MAX_MONTHLY_COST_USD:
        raise PolicyError(
            f"{field}: value exceeds the maximum supported USD amount "
            f"({MAX_MONTHLY_COST_USD})"
        )

    return result


def require_object(value: Any, field: str) -> dict:
    if not isinstance(value, dict):
        raise PolicyError(f"{field}: expected an object")
    return value


def require_string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise PolicyError(f"{field}: expected a non-empty string")
    return value


def require_exact_keys(
    value: dict,
    expected: set[str],
    field: str,
) -> None:
    missing = expected - set(value)
    unexpected = set(value) - expected

    if missing:
        raise PolicyError(
            f"{field}: missing required fields: {sorted(missing)}"
        )

    if unexpected:
        raise PolicyError(
            f"{field}: unexpected fields: {sorted(unexpected)}"
        )


def load_json(path: Path) -> dict:
    try:
        with path.open("r", encoding="utf-8-sig") as file:
            return require_object(
                json.load(file, parse_float=Decimal),
                str(path),
            )
    except FileNotFoundError as exc:
        raise PolicyError(f"File not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise PolicyError(
            f"Invalid JSON in {path}, line {exc.lineno}"
        ) from exc


def validate_policy(policy: dict) -> None:
    policy = require_object(policy, "policy")

    require_exact_keys(
        policy,
        {
            "policy_version",
            "currency",
            "cost_period",
            "environments",
            "attribution",
            "estimation",
        },
        "policy",
    )

    version = require_string(
        policy.get("policy_version"),
        "policy.policy_version",
    )

    if not re.fullmatch(SEMVER_PATTERN, version):
        raise PolicyError("Invalid policy_version; expected semantic version")

    if policy.get("currency") != "USD":
        raise PolicyError("Policy currency must be USD")

    if policy.get("cost_period") != "monthly":
        raise PolicyError("Policy cost_period must be monthly")

    environments = require_object(
        policy.get("environments"),
        "policy.environments",
    )

    expected_environments = {"dev", "staging", "prod"}

    require_exact_keys(
        environments,
        expected_environments,
        "policy.environments",
    )

    environment_keys = {
        "monthly_budget_usd",
        "default_resource_monthly_cap_usd",
        "resource_type_caps_usd",
    }

    for environment, config in environments.items():
        config = require_object(
            config,
            f"policy.environments.{environment}",
        )

        require_exact_keys(
            config,
            environment_keys,
            f"policy.environments.{environment}",
        )

        parse_cost(
            config["monthly_budget_usd"],
            f"{environment}.monthly_budget_usd",
        )

        parse_cost(
            config["default_resource_monthly_cap_usd"],
            f"{environment}.default_resource_monthly_cap_usd",
        )

        type_caps = require_object(
            config["resource_type_caps_usd"],
            f"{environment}.resource_type_caps_usd",
        )

        for resource_type, cap in type_caps.items():
            if not isinstance(resource_type, str) or not re.fullmatch(
                r"aws_[a-z0-9_]+",
                resource_type,
            ):
                raise PolicyError(
                    f"Invalid AWS resource type cap key: {resource_type!r}"
                )

            parse_cost(
                cap,
                f"{environment}.resource_type_caps_usd.{resource_type}",
            )

    attribution = require_object(
        policy.get("attribution"),
        "policy.attribution",
    )

    require_exact_keys(
        attribution,
        {"required_tags", "environment_tag_values"},
        "policy.attribution",
    )

    required_tags = attribution["required_tags"]
    allowed_environments = attribution["environment_tag_values"]

    if (
        not isinstance(required_tags, list)
        or not required_tags
        or any(
            not isinstance(tag, str) or not tag.strip()
            for tag in required_tags
        )
        or len(required_tags) != len(set(required_tags))
    ):
        raise PolicyError(
            "attribution.required_tags must be a unique "
            "non-empty string array"
        )

    if (
        not isinstance(allowed_environments, list)
        or not allowed_environments
        or any(
            not isinstance(value, str)
            or value not in expected_environments
            for value in allowed_environments
        )
        or len(allowed_environments) != len(set(allowed_environments))
    ):
        raise PolicyError("Invalid attribution.environment_tag_values")

    if not {"Environment", "Owner", "Project"}.issubset(required_tags):
        raise PolicyError(
            "Required attribution tags must include "
            "Environment, Owner, and Project"
        )

    estimation = require_object(
        policy.get("estimation"),
        "policy.estimation",
    )
    require_exact_keys(
        estimation,
        {
            "usage_assumptions_documentation_required",
            "uncertainty_disclosure_required",
        },
        "policy.estimation",
    )
    for field in (
        "usage_assumptions_documentation_required",
        "uncertainty_disclosure_required",
    ):
        if not isinstance(estimation[field], bool):
            raise PolicyError(f"policy.estimation.{field} must be a boolean")



def validate_report(report: dict, environment: str) -> tuple[list, Decimal]:
    report = require_object(report, "normalized report")
    require_exact_keys(
        report,
        {"report_version", "currency", "estimator", "summary", "resources"},
        "normalized report",
    )

    if report.get("report_version") != "1.0.0":
        raise PolicyError("Unsupported normalized report version")

    if report.get("currency") != "USD":
        raise PolicyError("Normalized report currency must be USD")

    estimator = require_object(report.get("estimator"), "report.estimator")

    if estimator.get("name") != "infracost":
        raise PolicyError("Normalized report estimator must be infracost")

    require_string(
        estimator.get("version"),
        "report.estimator.version",
    )

    summary = require_object(report.get("summary"), "report.summary")
    require_exact_keys(
        summary,
        {
            "resource_count",
            "costed_resource_count",
            "total_monthly_cost_usd",
            "resource_total_monthly_cost_usd",
            "reconciled",
        },
        "report.summary",
    )

    if summary.get("reconciled") is not True:
        raise PolicyError("Normalized report is not reconciled")

    resources = report.get("resources")

    if not isinstance(resources, list):
        raise PolicyError("report.resources must be an array")

    resource_count = summary.get("resource_count")

    if (
        not isinstance(resource_count, int)
        or isinstance(resource_count, bool)
        or resource_count != len(resources)
    ):
        raise PolicyError("Normalized report resource_count mismatch")

    declared_costed_count = summary.get("costed_resource_count")

    if (
        not isinstance(declared_costed_count, int)
        or isinstance(declared_costed_count, bool)
        or declared_costed_count < 0
    ):
        raise PolicyError(
            "Normalized report costed_resource_count must be "
            "a non-negative integer"
        )

    declared_total = parse_cost(
        summary.get("total_monthly_cost_usd"),
        "report.summary.total_monthly_cost_usd",
    )

    declared_resource_total = parse_cost(
        summary.get("resource_total_monthly_cost_usd"),
        "report.summary.resource_total_monthly_cost_usd",
    )

    calculated_total = Decimal("0")
    calculated_costed_count = 0
    seen_ids = set()
    seen_addresses = set()

    for index, resource in enumerate(resources):
        field = f"report.resources[{index}]"

        resource = require_object(resource, field)
        require_exact_keys(
            resource,
            {
                "resource_id", "address", "type", "tags", "is_supported",
                "is_free", "unsupported_pricing", "base_monthly_cost_usd",
                "usage_monthly_cost_usd", "monthly_cost_usd", "cost_components",
            },
            field,
        )

        resource_id = require_string(
            resource.get("resource_id"),
            f"{field}.resource_id",
        )

        if resource_id in seen_ids:
            raise PolicyError(f"Duplicate resource identity: {resource_id}")

        seen_ids.add(resource_id)

        address = require_string(
            resource.get("address"),
            f"{field}.address",
        )

        if address in seen_addresses:
            raise PolicyError(f"Duplicate resource address: {address}")
        seen_addresses.add(address)

        require_string(resource.get("type"), f"{field}.type")

        if resource.get("is_supported") is not True:
            raise PolicyError(f"{address}: resource pricing is unsupported")

        if resource.get("unsupported_pricing") is not False:
            raise PolicyError(f"{address}: incomplete or unsupported pricing")

        is_free = resource.get("is_free")

        if not isinstance(is_free, bool):
            raise PolicyError(f"{address}: is_free must be a boolean")

        base_cost = parse_cost(
            resource.get("base_monthly_cost_usd"),
            f"{address}.base_monthly_cost_usd",
        )

        usage_cost = parse_cost(
            resource.get("usage_monthly_cost_usd"),
            f"{address}.usage_monthly_cost_usd",
        )

        monthly_cost = parse_cost(
            resource.get("monthly_cost_usd"),
            f"{address}.monthly_cost_usd",
        )

        if base_cost + usage_cost != monthly_cost:
            raise PolicyError(
                f"{address}: base plus usage cost does not equal "
                "monthly cost"
            )

        if is_free and monthly_cost != 0:
            raise PolicyError(
                f"{address}: free resource cannot have a non-zero cost"
            )

        cost_components = resource.get("cost_components")

        if not isinstance(cost_components, list):
            raise PolicyError(
                f"{address}: cost_components must be an array"
            )

        if cost_components:
            calculated_costed_count += 1

        component_base_total = Decimal("0")
        component_usage_total = Decimal("0")
        component_total = Decimal("0")
        for component_index, component in enumerate(cost_components):
            component_field = f"{address}.cost_components[{component_index}]"
            component = require_object(component, component_field)
            require_exact_keys(
                component,
                {
                    "resource_address", "component_path", "name", "unit",
                    "price", "quantity", "base_monthly_cost_usd",
                    "usage_monthly_cost_usd", "total_monthly_cost_usd",
                    "usage_based",
                },
                component_field,
            )
            if component["resource_address"] != address:
                raise PolicyError(
                    f"{component_field}: resource address does not match parent"
                )
            for field_name in ("component_path", "name", "unit"):
                require_string(component[field_name], f"{component_field}.{field_name}")
            if component["usage_based"] is not None and not isinstance(
                component["usage_based"], bool
            ):
                raise PolicyError(
                    f"{component_field}.usage_based must be a boolean or null"
                )
            parse_cost(component["price"], f"{component_field}.price")
            parse_cost(component["quantity"], f"{component_field}.quantity")
            component_base = parse_cost(
                component["base_monthly_cost_usd"],
                f"{component_field}.base_monthly_cost_usd",
            )
            component_usage = parse_cost(
                component["usage_monthly_cost_usd"],
                f"{component_field}.usage_monthly_cost_usd",
            )
            component_monthly = parse_cost(
                component["total_monthly_cost_usd"],
                f"{component_field}.total_monthly_cost_usd",
            )
            if component_base + component_usage != component_monthly:
                raise PolicyError(
                    f"{component_field}: base plus usage does not equal component total"
                )
            component_base_total += component_base
            component_usage_total += component_usage
            component_total += component_monthly

        if cost_components and (
            component_base_total != base_cost
            or component_usage_total != usage_cost
            or component_total != monthly_cost
        ):
            raise PolicyError(
                f"{address}: cost component totals do not reconcile with resource totals"
            )

        tags = require_object(
            resource.get("tags"),
            f"{address}.tags",
        )

        for key, value in tags.items():
            if (
                not isinstance(key, str)
                or not key.strip()
                or not isinstance(value, str)
            ):
                raise PolicyError(
                    f"{address}: tag keys must be non-empty strings and values must be strings"
                )

        calculated_total += monthly_cost

    if calculated_costed_count != declared_costed_count:
        raise PolicyError(
            "Normalized report costed_resource_count mismatch"
        )

    if calculated_total != declared_total:
        raise PolicyError(
            "Normalized report total does not reconcile "
            "with resource totals"
        )

    if calculated_total != declared_resource_total:
        raise PolicyError(
            "Normalized report resource total does not reconcile"
        )

    return resources, declared_total


def validate_uncertainty_policy(policy: dict) -> None:
    require_exact_keys(
        policy,
        {
            "uncertainty_policy_version",
            "method",
            "currency",
            "cost_period",
            "max_usage_assumption_ratio",
            "unsupported_pricing",
        },
        "uncertainty_policy",
    )
    version = require_string(
        policy["uncertainty_policy_version"],
        "uncertainty_policy.uncertainty_policy_version",
    )
    if not re.fullmatch(SEMVER_PATTERN, version):
        raise PolicyError("Invalid uncertainty policy semantic version")
    if policy["method"] != "usage_assumption_cost_ratio":
        raise PolicyError("Unsupported uncertainty measurement method")
    if policy["currency"] != "USD" or policy["cost_period"] != "monthly":
        raise PolicyError("Uncertainty policy must use USD/monthly")
    if policy["unsupported_pricing"] != "deny":
        raise PolicyError("Unsupported pricing must use fail-closed deny")
    ratios = require_object(
        policy["max_usage_assumption_ratio"],
        "uncertainty_policy.max_usage_assumption_ratio",
    )
    require_exact_keys(
        ratios, {"dev", "staging", "prod"},
        "uncertainty_policy.max_usage_assumption_ratio",
    )
    for env, value in ratios.items():
        if parse_cost(value, f"uncertainty_policy.{env}") > 1:
            raise PolicyError("Uncertainty ratios must be <= 1")


def evaluate_cost_policy(
    policy: dict,
    report: dict,
    environment: str,
    uncertainty_policy: dict | None = None,
    policy_sha256: str | None = None,
) -> dict:
    validate_policy(policy)
    if uncertainty_policy is not None:
        validate_uncertainty_policy(uncertainty_policy)

    if environment not in policy["environments"]:
        raise PolicyError(f"Unknown target environment: {environment}")

    resources, total = validate_report(report, environment)

    environment_policy = policy["environments"][environment]

    budget = parse_cost(
        environment_policy["monthly_budget_usd"],
        "monthly_budget_usd",
    )

    default_cap = parse_cost(
        environment_policy["default_resource_monthly_cap_usd"],
        "default_resource_monthly_cap_usd",
    )

    type_caps = environment_policy["resource_type_caps_usd"]
    required_tags = policy["attribution"]["required_tags"]
    allowed_environments = policy["attribution"]["environment_tag_values"]

    violations = []
    usage_assumption_cost = sum(
        (
            parse_cost(
                resource["usage_monthly_cost_usd"],
                f"{resource['address']}.usage_monthly_cost_usd",
            )
            for resource in resources
        ),
        Decimal("0"),
    )
    if usage_assumption_cost > total:
        raise PolicyError(
            "Aggregate usage-based cost exceeds total estimated cost"
        )
    usage_assumption_ratio = (
        usage_assumption_cost / total if total > 0 else Decimal("0")
    )
    maximum_usage_assumption_ratio = (
        parse_cost(
            uncertainty_policy["max_usage_assumption_ratio"][environment],
            f"uncertainty_policy.max_usage_assumption_ratio.{environment}",
        )
        if uncertainty_policy is not None else Decimal("1")
    )
    usage_assumption_resource_count = sum(
        1 for resource in resources
        if parse_cost(
            resource["usage_monthly_cost_usd"],
            f"{resource['address']}.usage_monthly_cost_usd",
        ) > 0
    )

    if (
        uncertainty_policy is not None
        and usage_assumption_ratio > maximum_usage_assumption_ratio
    ):
        violations.append({
            "policy_id": "COST-ESTIMATION-001",
            "environment": environment,
            "observed_ratio": str(usage_assumption_ratio),
            "configured_maximum_ratio": str(maximum_usage_assumption_ratio),
            "usage_assumption_cost_usd": str(usage_assumption_cost),
            "total_estimated_cost_usd": str(total),
            "message": (
                "Usage-assumption costs exceed the configured share "
                "of the total estimate."
            ),
        })

    if total > budget:
        violations.append({
            "policy_id": "COST-BUDGET-001",
            "environment": environment,
            "observed_value_usd": str(total),
            "configured_limit_usd": str(budget),
            "message": (
                f"Projected monthly cost exceeds the {environment} "
                "environment budget."
            ),
        })

    for resource in resources:
        address = resource["address"]
        resource_type = resource["type"]

        resource_cost = parse_cost(
            resource["monthly_cost_usd"],
            f"{address}.monthly_cost_usd",
        )

        resource_cap = parse_cost(
            type_caps.get(resource_type, default_cap),
            f"{resource_type}.resource_cap",
        )

        if resource_cost > resource_cap:
            violations.append({
                "policy_id": "COST-RESOURCE-001",
                "environment": environment,
                "resource_id": resource["resource_id"],
                "resource_address": address,
                "resource_type": resource_type,
                "observed_value_usd": str(resource_cost),
                "configured_limit_usd": str(resource_cap),
                "message": (
                    f"{address} exceeds its individual monthly "
                    "resource cost limit."
                ),
            })

        tags = resource["tags"]

        for tag in required_tags:
            if not tags.get(tag, "").strip():
                violations.append({
                    "policy_id": "COST-ATTRIBUTION-001",
                    "environment": environment,
                    "resource_id": resource["resource_id"],
                    "resource_address": address,
                    "tag": tag,
                    "message": f"{address} is missing required tag {tag}.",
                })

        tagged_environment = tags.get("Environment")

        if tagged_environment:
            if tagged_environment not in allowed_environments:
                violations.append({
                    "policy_id": "COST-ATTRIBUTION-002",
                    "environment": environment,
                    "resource_id": resource["resource_id"],
                    "resource_address": address,
                    "observed_value": tagged_environment,
                    "message": (
                        f"{address} has an invalid Environment tag value."
                    ),
                })
            elif tagged_environment != environment:
                violations.append({
                    "policy_id": "COST-ATTRIBUTION-003",
                    "environment": environment,
                    "resource_id": resource["resource_id"],
                    "resource_address": address,
                    "observed_value": tagged_environment,
                    "expected_value": environment,
                    "message": (
                        f"{address} Environment tag does not match "
                        "the target environment."
                    ),
                })

    return {
        "evaluation_version": "1.0.0",
        "policy_version": policy["policy_version"],
        "policy_sha256": policy_sha256,
        "uncertainty_policy_version": (
            uncertainty_policy["uncertainty_policy_version"]
            if uncertainty_policy is not None else None
        ),
        "environment": environment,
        "currency": "USD",
        "cost_period": "monthly",
        "status": "DENY" if violations else "PASS",
        "estimation_uncertainty": {
            "method": "usage_assumption_cost_ratio",
            "usage_assumption_cost_usd": str(usage_assumption_cost),
            "total_estimated_cost_usd": str(total),
            "usage_assumption_ratio": str(usage_assumption_ratio),
            "maximum_usage_assumption_ratio": str(maximum_usage_assumption_ratio),
            "resources_with_usage_assumptions": usage_assumption_resource_count,
            "resource_count": len(resources),
            "unsupported_or_unpriced_resources": 0,
            "pricing_completeness": "complete",
            "interpretation": (
                "Ratio measures the share of estimated cost represented "
                "by usage-based components; it is not a statistical "
                "confidence interval."
            ),
        },
        "summary": {
            "projected_monthly_cost_usd": str(total),
            "monthly_budget_usd": str(budget),
            "resource_count": len(resources),
            "violation_count": len(violations),
        },
        "violations": violations,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Evaluate normalized costs against Cost Gate policies."
    )

    parser.add_argument("--policy", required=True)
    parser.add_argument("--report", required=True)
    parser.add_argument("--uncertainty-policy", required=True)
    parser.add_argument("--environment", required=True)
    parser.add_argument("--output", default="-")

    return parser


def main() -> int:
    args = build_parser().parse_args()

    try:
        policy = load_json(Path(args.policy))
        report = load_json(Path(args.report))
        uncertainty_policy = load_json(Path(args.uncertainty_policy))
        policy_sha256 = hashlib.sha256(Path(args.policy).read_bytes()).hexdigest()

        result = evaluate_cost_policy(
            policy,
            report,
            args.environment,
            uncertainty_policy,
            policy_sha256,
        )

        exit_code = 1 if result["status"] == "DENY" else 0

    except (PolicyError, OSError) as exc:
        result = {
            "evaluation_version": "1.0.0",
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
            "evaluation_version": "1.0.0",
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
