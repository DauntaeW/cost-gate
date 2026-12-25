#!/usr/bin/env python3
"""Enforce approved, monotonic cost-policy transitions."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path


MAX_POLICY_AMOUNT = Decimal("1000000000000")


class GovernanceError(Exception):
    """Raised when a policy transition cannot be trusted."""


def read_json(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"), parse_float=Decimal)
    except FileNotFoundError as exc:
        raise GovernanceError(f"Required file not found: {path}") from exc
    except (json.JSONDecodeError, OSError) as exc:
        raise GovernanceError(f"Unable to read {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise GovernanceError(f"{path}: expected a JSON object")
    return value


def semver(value: object, field: str) -> tuple[int, int, int]:
    if not isinstance(value, str) or not re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", value):
        raise GovernanceError(f"{field}: expected canonical semantic version")
    return tuple(int(part) for part in value.split("."))


def digest(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError as exc:
        raise GovernanceError(f"Unable to hash {path}: {exc}") from exc


def _decimal(value: object, field: str) -> Decimal:
    if isinstance(value, bool):
        raise GovernanceError(f"{field}: boolean is not a monetary value")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise GovernanceError(f"{field}: invalid monetary value") from exc
    if not result.is_finite() or result < 0:
        raise GovernanceError(f"{field}: expected finite non-negative value")
    if result > MAX_POLICY_AMOUNT:
        raise GovernanceError(f"{field}: exceeds maximum supported monetary value")
    return result


def detect_weakening(old: dict, new: dict) -> list[str]:
    """Return policy dimensions where the candidate permits more risk/spend."""
    weakening: list[str] = []
    old_envs, new_envs = old.get("environments"), new.get("environments")
    if not isinstance(old_envs, dict) or not isinstance(new_envs, dict):
        raise GovernanceError("Policy environments must be objects")

    if set(old_envs) != set(new_envs):
        weakening.append("environment_scope_changed")

    for env in sorted(set(old_envs) & set(new_envs)):
        before, after = old_envs[env], new_envs[env]
        if not isinstance(before, dict) or not isinstance(after, dict):
            raise GovernanceError(f"Environment policy {env} must be an object")
        for key in ("monthly_budget_usd", "default_resource_monthly_cap_usd"):
            if key not in before or key not in after:
                raise GovernanceError(f"Missing {env}.{key}")
            if _decimal(after[key], f"{env}.{key}") > _decimal(before[key], f"{env}.{key}"):
                weakening.append(f"{env}.{key}_increased")
        old_caps, new_caps = before.get("resource_type_caps_usd"), after.get("resource_type_caps_usd")
        if not isinstance(old_caps, dict) or not isinstance(new_caps, dict):
            raise GovernanceError(f"{env}.resource_type_caps_usd must be objects")
        for resource_type in sorted(set(old_caps) | set(new_caps)):
            if resource_type not in old_caps:
                # Adding a specific cap overrides the default; it weakens only if higher.
                if _decimal(new_caps[resource_type], f"{env}.{resource_type}") > _decimal(before["default_resource_monthly_cap_usd"], f"{env}.default_cap"):
                    weakening.append(f"{env}.{resource_type}_cap_added_above_default")
            elif resource_type not in new_caps:
                # Removing a cap falls back to the default cap.
                if _decimal(after["default_resource_monthly_cap_usd"], f"{env}.default_cap") > _decimal(old_caps[resource_type], f"{env}.{resource_type}"):
                    weakening.append(f"{env}.{resource_type}_cap_removed")
            elif _decimal(new_caps[resource_type], f"{env}.{resource_type}") > _decimal(old_caps[resource_type], f"{env}.{resource_type}"):
                weakening.append(f"{env}.{resource_type}_cap_increased")

    old_attr, new_attr = old.get("attribution"), new.get("attribution")
    if not isinstance(old_attr, dict) or not isinstance(new_attr, dict):
        raise GovernanceError("Policy attribution must be objects")
    old_required, new_required = old_attr.get("required_tags"), new_attr.get("required_tags")
    old_allowed, new_allowed = old_attr.get("environment_tag_values"), new_attr.get("environment_tag_values")
    if not all(isinstance(v, list) for v in (old_required, new_required, old_allowed, new_allowed)):
        raise GovernanceError("Attribution tag requirements and values must be arrays")
    if set(new_required) < set(old_required):
        weakening.append("required_attribution_tags_removed")
    if not set(new_allowed).issubset(set(old_allowed)):
        weakening.append("allowed_environment_values_expanded")

    old_est, new_est = old.get("estimation"), new.get("estimation")
    if not isinstance(old_est, dict) or not isinstance(new_est, dict):
        raise GovernanceError("Policy estimation settings must be objects")
    for key, value in old_est.items():
        if value is True and new_est.get(key) is not True:
            weakening.append(f"estimation_requirement_disabled:{key}")
    return sorted(set(weakening))


def validate_transition(base_policy_path: Path, candidate_policy_path: Path,
                        approvals_path: Path, baseline_path: Path,
                        now: datetime | None = None) -> dict:
    old = read_json(base_policy_path)
    new = read_json(candidate_policy_path)
    approvals = read_json(approvals_path)
    baseline = read_json(baseline_path)

    old_version = old.get("policy_version")
    new_version = new.get("policy_version")
    old_semver = semver(old_version, "base.policy_version")
    new_semver = semver(new_version, "candidate.policy_version")
    old_hash = digest(base_policy_path)
    new_hash = digest(candidate_policy_path)

    if baseline.get("policy_version") != old_version or baseline.get("policy_sha256") != old_hash:
        raise GovernanceError("Trusted baseline does not match the base policy version and exact-byte SHA-256")

    if approvals.get("approval_manifest_version") != "1.0.0":
        raise GovernanceError("Unsupported approval manifest version")
    entries = approvals.get("approved_transitions")
    if not isinstance(entries, list):
        raise GovernanceError("approved_transitions must be an array")

    if old_hash == new_hash:
        if old_version != new_version:
            raise GovernanceError("Policy version changed without a content change")
        return {
            "governance_version": "1.0.0", "status": "PASS", "transition": "unchanged",
            "base_policy_version": old_version, "candidate_policy_version": new_version,
            "base_policy_sha256": old_hash, "candidate_policy_sha256": new_hash,
            "weakening_dimensions": [], "approval_id": None,
        }

    if new_semver <= old_semver:
        if new_semver < old_semver:
            raise GovernanceError("Policy downgrade rejected")
        raise GovernanceError("Same policy version with different content rejected")

    weakening = detect_weakening(old, new)
    match = None
    for entry in entries:
        if not isinstance(entry, dict):
            raise GovernanceError("Approval manifest entries must be objects")
        if (entry.get("from_version") == old_version
            and entry.get("from_sha256") == old_hash
            and entry.get("to_version") == new_version
            and entry.get("to_sha256") == new_hash):
            match = entry
            break

    if match is None:
        raise GovernanceError("Policy change has no pre-approved exact version/hash transition in the trusted base manifest")

    required = {"approval_id", "approved_by", "approved_at", "change_summary", "weakening_approved"}
    if set(match) != required | {"from_version", "from_sha256", "to_version", "to_sha256"}:
        raise GovernanceError("Approval record has missing or unexpected fields")
    for key in ("approval_id", "approved_by", "change_summary"):
        if not isinstance(match[key], str) or not match[key].strip():
            raise GovernanceError(f"Approval record {key} must be non-empty")
    if not isinstance(match["weakening_approved"], bool):
        raise GovernanceError("weakening_approved must be boolean")
    try:
        approved_at = datetime.fromisoformat(match["approved_at"].replace("Z", "+00:00"))
    except (AttributeError, ValueError) as exc:
        raise GovernanceError("Approval approved_at must be an ISO-8601 timestamp") from exc
    if approved_at.tzinfo is None:
        raise GovernanceError("Approval approved_at must include a timezone")
    current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    if approved_at.astimezone(timezone.utc) > current:
        raise GovernanceError("Approval timestamp cannot be in the future")
    if weakening and match["weakening_approved"] is not True:
        raise GovernanceError("Policy weakens one or more controls without explicit weakening approval")

    return {
        "governance_version": "1.0.0", "status": "PASS", "transition": "approved_upgrade",
        "base_policy_version": old_version, "candidate_policy_version": new_version,
        "base_policy_sha256": old_hash, "candidate_policy_sha256": new_hash,
        "weakening_dimensions": weakening, "approval_id": match["approval_id"],
        "approved_by": match["approved_by"], "approved_at": match["approved_at"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-policy", required=True)
    parser.add_argument("--candidate-policy", required=True)
    parser.add_argument("--approved-transitions", required=True)
    parser.add_argument("--trusted-baseline", required=True)
    parser.add_argument("--output", default="-")
    args = parser.parse_args()
    try:
        result = validate_transition(Path(args.base_policy), Path(args.candidate_policy),
                                     Path(args.approved_transitions), Path(args.trusted_baseline))
        code = 0
    except (GovernanceError, OSError) as exc:
        result = {"governance_version": "1.0.0", "status": "DENY",
                  "error": {"type": type(exc).__name__, "message": str(exc)}}
        code = 1
    serialized = json.dumps(result, indent=2, sort_keys=True) + "\\n"
    if args.output == "-":
        print(serialized, end="")
    else:
        target = Path(args.output)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(serialized, encoding="utf-8")
    return code


if __name__ == "__main__":
    sys.exit(main())
