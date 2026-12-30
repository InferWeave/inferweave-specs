"""The protocol validation gate runs on Woodpecker for PRs and main."""
from pathlib import Path
import unittest
import yaml

ROOT=Path(__file__).resolve().parents[1]

class TestProtocolCI(unittest.TestCase):
    def test_contract(self):
        path=ROOT/".woodpecker"/"protocol.yml"
        self.assertTrue(path.is_file())
        cfg=yaml.safe_load(path.read_text())
        self.assertTrue(any("pull_request" in row["event"] and "branch" not in row for row in cfg["when"]))
        self.assertTrue(any("push" in row["event"] and row.get("branch")=="main" for row in cfg["when"]))
        step=next(s for s in cfg["steps"] if s["name"]=="validate")
        for cmd in ("python3 scripts/validate_specs.py","python3 scripts/validate_specs.py --self-test","python3 conformance/runner.py"):
            self.assertIn(cmd,step["commands"])
        self.assertNotIn("failure",step)
        self.assertFalse((ROOT/".github/workflows/protocol-ci.yml").exists())
