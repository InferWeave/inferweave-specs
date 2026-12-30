"""Check the scope and traceability of the rejoin proposal, not runtime behavior."""

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def spec(number):
    return next((ROOT / "specs").glob(f"{number}_*.md")).read_text()


class TestRejoinDraft(unittest.TestCase):
    def test_one_admission_rule(self):
        admission = spec(47).split("### 6.13", 1)[-1].split("## 7.", 1)[0]
        self.assertIn("gateway-side inference", admission)
        self.assertIn("single-use", admission)
        self.assertIn("physical serial", admission)
        self.assertIn("pending claim takes precedence", spec(71))
        self.assertIn("R6 only when `Alt` = `none`", " ".join(spec(71).split()))
        self.assertIn("R3 for saturated alternatives", " ".join(spec(71).split()))
        self.assertIn("approval_mode", admission)
        self.assertIn("durable receipt echo", admission)
        self.assertIn("authenticated withdrawal", admission)
        self.assertIn("missing or mismatched echo", " ".join(spec(70).split()))
        for condition in range(1, 8):
            self.assertIn(f"**R{condition} ", admission)
        for number in (64, 70, 71):
            self.assertIn("spec 47 section 6.13", spec(number).lower())
        self.assertNotIn("Q2 unresolved", spec(70))
        self.assertNotIn(
            "controller registers as a sidecar identity", " ".join(spec(70).split())
        )

    def test_inference_never_reports_a_terminal_rollback_prematurely(self):
        feedback = " ".join(spec(71).split())
        inputs = feedback.split("Operator rejection, revocation or expiry", 1)[1].split(
            "If the mapping", 1
        )[0]
        self.assertIn("(`FAILED`, `in_progress`, absent)", inputs)
        self.assertIn("only on confirmed rollback failure", inputs)
        self.assertIn("(`ACTIVE`, `rolled_back`, absent)", inputs)
        self.assertIn("unknown rollback outcome", inputs)
        self.assertIn("R7 only when `Alt` = `none` and `C` holds", inputs)
        self.assertIn("R2, R3 and R4 retain precedence", inputs)

    def test_no_reporter_preserves_unknown_outcomes(self):
        node = " ".join(spec(70).split())
        self.assertIn("neither tenant can report", node)
        self.assertIn("deferred failure record", node)
        self.assertIn("unbound failure", node)
        self.assertIn("never fabricate a gateway event ID", node)
        self.assertIn("operator reconciliation receipt", node)
        self.assertIn("first subsequent authorized heartbeat", node)
        self.assertNotIn(
            "the heartbeat state sequence matches the transition table", node
        )
        self.assertNotIn(
            "the heartbeat reports the `failureReason` until an operator acts", node
        )

    def test_rollback_wait_is_bounded_and_nonrecursive(self):
        node = " ".join(spec(70).split())
        self.assertIn("rollback approval wait", node)
        self.assertIn("no second rollback", node)
        self.assertIn("independent plan", node)
        self.assertNotIn("a rollback would wait for an operator", node)
        self.assertIn("pending rollback", spec(71))
        self.assertNotIn("left only by the rollback result", spec(71))
        self.assertNotIn("each go to FAILED, roll back", node)
        self.assertIn("recovery timeout is terminal", node)

    def test_manual_approval_does_not_enroll(self):
        node = " ".join(spec(70).split())
        self.assertIn("proof-only claims require separate operator enrollment", node)
        self.assertIn("new authenticated registration", node)
        self.assertNotIn(
            "approval via a real approval flow whenever a condition fails", node
        )

    def test_proof_and_activation_remain_gated(self):
        record = "2026-12-29-gateway-inferred-rejoin.md"
        decision = (ROOT / "decisions" / record).read_text()
        self.assertIn("IW-SWAP-002", decision)
        self.assertIn("activation blocked", decision)
        self.assertIn(record, (ROOT / "OPEN_GATES.md").read_text())
        graph = json.loads((ROOT / "contracts/canonical-task-graph.json").read_text())
        task = next(t for t in graph["tasks"] if t["id"] == "P4-T17")
        self.assertEqual(task["proof_status"], "owed")
        for number in ("47", "64", "70", "71"):
            self.assertTrue(any(s.startswith(number + "_") for s in task["specs"]))


if __name__ == "__main__":
    unittest.main()
