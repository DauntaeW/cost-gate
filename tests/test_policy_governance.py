import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from scripts.policy_governance import GovernanceError, validate_transition


BASE = {
    "policy_version": "1.0.0", "currency": "USD", "cost_period": "monthly",
    "environments": {
        "dev": {"monthly_budget_usd": 100, "default_resource_monthly_cap_usd": 50, "resource_type_caps_usd": {}},
        "staging": {"monthly_budget_usd": 300, "default_resource_monthly_cap_usd": 100, "resource_type_caps_usd": {}},
        "prod": {"monthly_budget_usd": 1000, "default_resource_monthly_cap_usd": 250, "resource_type_caps_usd": {}}
    },
    "attribution": {"required_tags": ["Environment", "Owner", "Project"], "environment_tag_values": ["dev", "staging", "prod"]},
    "estimation": {"usage_assumptions_documentation_required": True, "uncertainty_disclosure_required": True}
}


class PolicyGovernanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.base = self.root / "base.json"
        self.candidate = self.root / "candidate.json"
        self.approvals = self.root / "approvals.json"
        self.baseline = self.root / "baseline.json"
        self.base.write_text(json.dumps(BASE, indent=2) + "\n", encoding="utf-8")
        digest = hashlib.sha256(self.base.read_bytes()).hexdigest()
        self.baseline.write_text(json.dumps({"policy_version": "1.0.0", "policy_sha256": digest}), encoding="utf-8")
        self.approvals.write_text(json.dumps({"approval_manifest_version": "1.0.0", "approved_transitions": []}), encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def run_candidate(self, candidate, approval=None):
        self.candidate.write_text(json.dumps(candidate, indent=2) + "\n", encoding="utf-8")
        manifest = {"approval_manifest_version": "1.0.0", "approved_transitions": [approval] if approval else []}
        self.approvals.write_text(json.dumps(manifest), encoding="utf-8")
        return validate_transition(self.base, self.candidate, self.approvals, self.baseline)

    def approval_for(self, candidate, weakening=False):
        self.candidate.write_text(json.dumps(candidate, indent=2) + "\n", encoding="utf-8")
        return {
            "from_version": "1.0.0",
            "from_sha256": hashlib.sha256(self.base.read_bytes()).hexdigest(),
            "to_version": candidate["policy_version"],
            "to_sha256": hashlib.sha256(self.candidate.read_bytes()).hexdigest(),
            "approval_id": "POLICY-APPROVAL-001",
            "approved_by": "platform-governance",
            "approved_at": "2026-12-24T12:00:00Z",
            "change_summary": "Approved policy update for governance test",
            "weakening_approved": weakening
        }

    def test_unchanged_policy_passes_with_exact_hash(self):
        result = self.run_candidate(BASE)
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["transition"], "unchanged")
        self.assertEqual(result["candidate_policy_sha256"], hashlib.sha256(self.base.read_bytes()).hexdigest())

    def test_unapproved_policy_change_is_denied(self):
        candidate = json.loads(json.dumps(BASE))
        candidate["policy_version"] = "1.1.0"
        with self.assertRaisesRegex(GovernanceError, "no pre-approved"):
            self.run_candidate(candidate)

    def test_approved_tightening_upgrade_passes(self):
        candidate = json.loads(json.dumps(BASE))
        candidate["policy_version"] = "1.1.0"
        candidate["environments"]["dev"]["monthly_budget_usd"] = 90
        approval = self.approval_for(candidate)
        result = self.run_candidate(candidate, approval)
        self.assertEqual(result["transition"], "approved_upgrade")
        self.assertEqual(result["weakening_dimensions"], [])

    def test_same_version_different_content_is_denied(self):
        candidate = json.loads(json.dumps(BASE))
        candidate["environments"]["dev"]["monthly_budget_usd"] = 90
        with self.assertRaisesRegex(GovernanceError, "Same policy version"):
            self.run_candidate(candidate, self.approval_for(candidate))

    def test_downgrade_is_denied(self):
        candidate = json.loads(json.dumps(BASE))
        candidate["policy_version"] = "0.9.0"
        with self.assertRaisesRegex(GovernanceError, "downgrade"):
            self.run_candidate(candidate, self.approval_for(candidate))

    def test_weakening_requires_explicit_approval(self):
        candidate = json.loads(json.dumps(BASE))
        candidate["policy_version"] = "1.1.0"
        candidate["environments"]["dev"]["monthly_budget_usd"] = 125
        approval = self.approval_for(candidate, weakening=False)
        with self.assertRaisesRegex(GovernanceError, "weakens"):
            self.run_candidate(candidate, approval)

    def test_approved_weakening_is_traceable(self):
        candidate = json.loads(json.dumps(BASE))
        candidate["policy_version"] = "1.1.0"
        candidate["environments"]["dev"]["monthly_budget_usd"] = 125
        approval = self.approval_for(candidate, weakening=True)
        result = self.run_candidate(candidate, approval)
        self.assertIn("dev.monthly_budget_usd_increased", result["weakening_dimensions"])
        self.assertEqual(result["approval_id"], "POLICY-APPROVAL-001")



    def test_noncanonical_semver_is_rejected(self):
        for version in ("01.0.0", "1.00.0", "1.0.00", "v1.0.0"):
            candidate = json.loads(json.dumps(BASE))
            candidate["policy_version"] = version
            with self.subTest(version=version), self.assertRaisesRegex(GovernanceError, "canonical semantic version"):
                self.run_candidate(candidate)

    def test_malformed_transition_hash_is_not_accepted(self):
        candidate = json.loads(json.dumps(BASE))
        candidate["policy_version"] = "1.1.0"
        candidate["environments"]["dev"]["monthly_budget_usd"] = 90
        approval = self.approval_for(candidate)
        approval["from_sha256"] = "not-a-sha256"
        with self.assertRaisesRegex(GovernanceError, "no pre-approved"):
            self.run_candidate(candidate, approval)

    def test_excessive_policy_amount_is_rejected(self):
        candidate = json.loads(json.dumps(BASE))
        candidate["policy_version"] = "1.1.0"
        candidate["environments"]["dev"]["monthly_budget_usd"] = "1000000000000.01"
        with self.assertRaisesRegex(GovernanceError, "maximum supported"):
            self.run_candidate(candidate)


if __name__ == "__main__":
    unittest.main()
