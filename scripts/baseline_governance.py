#!/usr/bin/env python3
"""Enforce provenance and monotonicity when baseline snapshots change."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from scripts.baseline_validator import (
    BaselineValidationError,
    load_json,
    validate_baseline,
)

ENVIRONMENTS = ("dev", "staging", "prod")


class BaselineGovernanceError(Exception):
    """Raised when a baseline transition is not trustworthy."""


def _timestamp(value: str, field: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, ValueError) as exc:
        raise BaselineGovernanceError(f"{field}: invalid RFC3339 timestamp") from exc
    if parsed.tzinfo is None:
        raise BaselineGovernanceError(f"{field}: timestamp must include a timezone")
    return parsed.astimezone(timezone.utc)


def _is_ancestor(git_dir: Path, older: str, newer: str) -> bool:
    result = subprocess.run(
        ["git", "--git-dir", str(git_dir), "merge-base", "--is-ancestor", older, newer],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode == 0:
        return True
    if result.returncode == 1:
        return False
    raise BaselineGovernanceError(
        f"Unable to verify Git ancestry ({older} -> {newer}): "
        f"{result.stderr.strip() or result.returncode}"
    )


def _read_baseline(directory: Path, environment: str) -> dict:
    path = directory / f"{environment}.json"
    try:
        return load_json(path)
    except BaselineValidationError as exc:
        raise BaselineGovernanceError(str(exc)) from exc


def validate_transition(
    base_dir: Path,
    candidate_dir: Path,
    schema_path: Path,
    base_policy_path: Path,
    candidate_policy_path: Path,
    base_git_dir: Path,
    candidate_git_dir: Path,
    base_commit: str,
    candidate_commit: str,
    now: datetime | None = None,
) -> dict:
    """Validate all snapshots and enforce source-commit/timestamp monotonicity."""

    schema = load_json(schema_path)
    base_policy = load_json(base_policy_path)
    candidate_policy = load_json(candidate_policy_path)
    base_policy_bytes = base_policy_path.read_bytes()
    candidate_policy_bytes = candidate_policy_path.read_bytes()
    now_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)

    results = []
    for environment in ENVIRONMENTS:
        previous = _read_baseline(base_dir, environment)
        candidate = _read_baseline(candidate_dir, environment)

        try:
            validate_baseline(previous, schema, base_policy, base_policy_bytes)
            validate_baseline(candidate, schema, candidate_policy, candidate_policy_bytes)
        except BaselineValidationError as exc:
            raise BaselineGovernanceError(
                f"{environment}: baseline validation failed: {exc}"
            ) from exc

        previous_source = previous["source_commit"]
        candidate_source = candidate["source_commit"]

        if not _is_ancestor(base_git_dir, previous_source, base_commit):
            raise BaselineGovernanceError(
                f"{environment}: existing baseline source commit is not an ancestor "
                "of the PR base revision"
            )

        if not _is_ancestor(candidate_git_dir, candidate_source, candidate_commit):
            raise BaselineGovernanceError(
                f"{environment}: candidate baseline source commit is not an ancestor "
                "of the proposed revision"
            )

        previous_time = _timestamp(previous["generated_at"], f"{environment}.base.generated_at")
        candidate_time = _timestamp(candidate["generated_at"], f"{environment}.candidate.generated_at")

        if previous_time > now_utc or candidate_time > now_utc:
            raise BaselineGovernanceError(
                f"{environment}: baseline generation timestamp is in the future"
            )

        changed = previous != candidate
        if changed:
            if candidate_source == previous_source:
                raise BaselineGovernanceError(
                    f"{environment}: changed baseline must reference a newer source commit"
                )
            if not _is_ancestor(candidate_git_dir, previous_source, candidate_source):
                raise BaselineGovernanceError(
                    f"{environment}: candidate source commit is not a descendant "
                    "of the existing baseline source commit (stale or replayed proposal)"
                )
            if candidate_time <= previous_time:
                raise BaselineGovernanceError(
                    f"{environment}: changed baseline timestamp must advance monotonically"
                )

        results.append({
            "environment": environment,
            "status": "PASS",
            "changed": changed,
            "source_commit": candidate_source,
            "monthly_total_usd": candidate["monthly_total_usd"],
        })

    return {
        "governance_version": "1.0.0",
        "status": "PASS",
        "base_commit": base_commit,
        "candidate_commit": candidate_commit,
        "environments": results,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Validate baseline provenance and transition integrity."
    )
    parser.add_argument("--base-dir", required=True)
    parser.add_argument("--candidate-dir", required=True)
    parser.add_argument("--schema", required=True)
    parser.add_argument("--base-policy", required=True)
    parser.add_argument("--candidate-policy", required=True)
    parser.add_argument("--base-git-dir", required=True)
    parser.add_argument("--candidate-git-dir", required=True)
    parser.add_argument("--base-commit", required=True)
    parser.add_argument("--candidate-commit", required=True)
    parser.add_argument("--output", default="-")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        result = validate_transition(
            Path(args.base_dir),
            Path(args.candidate_dir),
            Path(args.schema),
            Path(args.base_policy),
            Path(args.candidate_policy),
            Path(args.base_git_dir),
            Path(args.candidate_git_dir),
            args.base_commit,
            args.candidate_commit,
        )
        exit_code = 0
    except (BaselineGovernanceError, BaselineValidationError, OSError) as exc:
        result = {
            "governance_version": "1.0.0",
            "status": "ERROR",
            "error": {"type": type(exc).__name__, "message": str(exc)},
        }
        exit_code = 2

    serialized = json.dumps(result, indent=2) + "\n"
    if args.output == "-":
        print(serialized, end="")
    else:
        try:
            output = Path(args.output)
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(serialized, encoding="utf-8")
        except OSError as exc:
            print(json.dumps({
                "governance_version": "1.0.0",
                "status": "ERROR",
                "error": {"type": "OutputError", "message": str(exc)},
            }, indent=2), file=sys.stderr)
            return 2
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
