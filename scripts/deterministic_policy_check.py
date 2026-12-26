#!/usr/bin/env python3
"""Run the Cost Gate policy evaluator repeatedly and prove byte-identical output."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path


def run_once(command: list[str], output: Path) -> bytes:
    completed = subprocess.run(command, capture_output=True, text=True, check=False)
    if not output.is_file():
        raise RuntimeError(
            "Policy evaluator did not produce its decision artifact; "
            f"exit={completed.returncode}; stderr={completed.stderr.strip()}"
        )
    payload = output.read_bytes()
    try:
        decision = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Decision artifact is not valid JSON: {exc}") from exc
    if decision.get("status") not in {"PASS", "DENY", "ERROR"}:
        raise RuntimeError("Decision artifact has no recognized terminal status")
    expected_exit = {"PASS": 0, "DENY": 1, "ERROR": 2}[decision["status"]]
    if completed.returncode != expected_exit:
        raise RuntimeError(
            f"Evaluator exit code {completed.returncode} does not match "
            f"decision status {decision['status']} (expected {expected_exit})"
        )
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--evaluator", required=True)
    parser.add_argument("--policy", required=True)
    parser.add_argument("--report", required=True)
    parser.add_argument("--uncertainty-policy", required=True)
    parser.add_argument("--environment", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--repetitions", type=int, default=5)
    parser.add_argument("--expected-status", choices=("PASS", "DENY", "ERROR"), default="PASS")
    args = parser.parse_args()

    if args.repetitions < 2 or args.repetitions > 20:
        parser.error("--repetitions must be between 2 and 20")

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    hashes: list[str] = []
    reference: bytes | None = None
    reference_status: str | None = None

    for index in range(args.repetitions):
        output = output_dir / f"decision-{index + 1}.json"
        command = [
            args.python, args.evaluator,
            "--policy", args.policy,
            "--report", args.report,
            "--uncertainty-policy", args.uncertainty_policy,
            "--environment", args.environment,
            "--output", str(output),
        ]
        payload = run_once(command, output)
        status = json.loads(payload)["status"]
        if status != args.expected_status:
            raise RuntimeError(
                f"Expected decision {args.expected_status}, received {status}"
            )
        if reference is None:
            reference = payload
            reference_status = status
        elif payload != reference:
            raise RuntimeError(
                f"Non-deterministic policy decision detected at repetition {index + 1}"
            )
        hashes.append(hashlib.sha256(payload).hexdigest())

    evidence = {
        "determinism_version": "1.0.0",
        "status": "PASS",
        "decision_status": reference_status,
        "repetitions": args.repetitions,
        "byte_identical": True,
        "sha256": hashes[0],
        "all_hashes_match": len(set(hashes)) == 1,
    }
    evidence_path = output_dir / "determinism-evidence.json"
    evidence_path.write_text(
        json.dumps(evidence, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(evidence, sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, ValueError) as exc:
        print(json.dumps({
            "determinism_version": "1.0.0",
            "status": "ERROR",
            "error": {"type": type(exc).__name__, "message": str(exc)},
        }, indent=2, sort_keys=True), file=sys.stderr)
        raise SystemExit(2)
