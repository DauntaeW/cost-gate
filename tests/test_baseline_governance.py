"""Tests for baseline provenance and monotonic transition governance."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch

from scripts.baseline_governance import (
    BaselineGovernanceError,
    validate_transition,
)

ROOT = Path(__file__).resolve().parents[1]


def policy():
    return json.loads((ROOT / "policies/cost-policy.json").read_text(encoding="utf-8-sig"))


def snapshot(environment="dev", source="a" * 40, generated="2026-12-20T12:00:00Z"):
    document = {
        "schema_version": "1.0.0",
        "environment": environment,
        "generated_at": generated,
        "source_commit": source,
        "policy_version": "1.0.0",
        "policy_sha256": "",
        "currency": "USD",
        "monthly_total_usd": "10",
        "estimator": {"name": "infracost", "version": "2.23.0"},
        "resources": [{
            "address": "aws_instance.app",
            "type": "aws_instance",
            "monthly_cost_usd": "10",
            "tags": {"Environment": environment, "Owner": "platform-engineering", "Project": "cost-gate"},
        }],
    }
    return document


class BaselineGovernanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.base_dir = self.root / "base"
        self.candidate_dir = self.root / "candidate"
        self.base_dir.mkdir()
        self.candidate_dir.mkdir()
        self.policy = policy()
        self.policy_bytes = (ROOT / "policies/cost-policy.json").read_bytes()
        self.schema = ROOT / "baselines/baseline.schema.json"
        self.base_policy = self.root / "base-policy.json"
        self.candidate_policy = self.root / "candidate-policy.json"
        self.base_policy.write_bytes(self.policy_bytes)
        self.candidate_policy.write_bytes(self.policy_bytes)
        self.old_source = "a" * 40
        self.new_source = "b" * 40
        for env in ("dev", "staging", "prod"):
            old = snapshot(env, self.old_source)
            new = snapshot(env, self.old_source)
            old["policy_sha256"] = hashlib.sha256(self.policy_bytes).hexdigest()
            new["policy_sha256"] = hashlib.sha256(self.policy_bytes).hexdigest()
            (self.base_dir / f"{env}.json").write_text(json.dumps(old), encoding="utf-8")
            (self.candidate_dir / f"{env}.json").write_text(json.dumps(new), encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def run_validation(self, now=None):
        return validate_transition(
            self.base_dir,
            self.candidate_dir,
            self.schema,
            self.base_policy,
            self.candidate_policy,
            self.root / "base.git",
            self.root / "candidate.git",
            "c" * 40,
            "d" * 40,
            now=now or datetime(2026, 12, 23, tzinfo=timezone.utc),
        )

    def test_unchanged_baselines_pass_with_valid_provenance(self):
        with patch("scripts.baseline_governance._is_ancestor", return_value=True):
            result = self.run_validation()
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(len(result["environments"]), 3)
        self.assertTrue(all(not item["changed"] for item in result["environments"]))

    def test_changed_baseline_requires_new_source_commit(self):
        candidate = json.loads((self.candidate_dir / "dev.json").read_text())
        candidate["monthly_total_usd"] = "11"
        candidate["resources"][0]["monthly_cost_usd"] = "11"
        (self.candidate_dir / "dev.json").write_text(json.dumps(candidate))
        with patch("scripts.baseline_governance._is_ancestor", return_value=True):
            with self.assertRaisesRegex(BaselineGovernanceError, "newer source commit"):
                self.run_validation()

    def test_changed_baseline_requires_source_descendant(self):
        candidate = json.loads((self.candidate_dir / "dev.json").read_text())
        candidate["source_commit"] = self.new_source
        candidate["generated_at"] = "2026-12-22T12:00:00Z"
        candidate["monthly_total_usd"] = "11"
        candidate["resources"][0]["monthly_cost_usd"] = "11"
        (self.candidate_dir / "dev.json").write_text(json.dumps(candidate))
        with patch("scripts.baseline_governance._is_ancestor", side_effect=[True, True, False]):
            with self.assertRaisesRegex(BaselineGovernanceError, "not a descendant"):
                self.run_validation()

    def test_changed_baseline_requires_timestamp_advance(self):
        candidate = json.loads((self.candidate_dir / "dev.json").read_text())
        candidate["source_commit"] = self.new_source
        candidate["monthly_total_usd"] = "11"
        candidate["resources"][0]["monthly_cost_usd"] = "11"
        (self.candidate_dir / "dev.json").write_text(json.dumps(candidate))
        with patch("scripts.baseline_governance._is_ancestor", return_value=True):
            with self.assertRaisesRegex(BaselineGovernanceError, "timestamp must advance"):
                self.run_validation()

    def test_future_timestamp_is_rejected(self):
        candidate = json.loads((self.candidate_dir / "dev.json").read_text())
        candidate["generated_at"] = "2027-01-01T00:00:00Z"
        (self.candidate_dir / "dev.json").write_text(json.dumps(candidate))
        with patch("scripts.baseline_governance._is_ancestor", return_value=True):
            with self.assertRaisesRegex(BaselineGovernanceError, "in the future"):
                self.run_validation()

    def test_source_commit_must_be_ancestor_of_candidate_revision(self):
        with patch("scripts.baseline_governance._is_ancestor", side_effect=[True, False]):
            with self.assertRaisesRegex(BaselineGovernanceError, "not an ancestor"):
                self.run_validation()

    def test_missing_environment_snapshot_fails_closed(self):
        (self.candidate_dir / "prod.json").unlink()
        with patch("scripts.baseline_governance._is_ancestor", return_value=True):
            with self.assertRaises(BaselineGovernanceError):
                self.run_validation()


if __name__ == "__main__":
    unittest.main()
