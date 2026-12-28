import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "evals"))

import gate  # noqa: E402


def item(item_id, status, incident=None):
    return {"id": item_id, "status": status, "incident": incident, "reasons": []}


def verdict(before, now, incident=None):
    baseline = {"items": [item("x", before, incident)] if before else []}
    report = {"items": [item("x", now, incident)] if now else []}
    return gate.compare(baseline, report)[0]["verdict"]


class Gate(unittest.TestCase):
    def test_passing_items_never_fail_the_gate(self):
        for before in ("PASS", "FAIL", None):
            self.assertIsNone(verdict(before, "PASS"))

    def test_regression_incident_and_new_item_fail_the_gate(self):
        self.assertEqual(verdict("PASS", "FAIL"), "regressão")
        self.assertEqual(verdict("FAIL", "FAIL", "INC-01"), "item de incidente falhando")
        self.assertEqual(verdict(None, "FAIL"), "item novo falhando")

    def test_known_failure_outside_incidents_is_only_reported(self):
        self.assertIsNone(verdict("FAIL", "FAIL"))

    def test_broken_evaluator_and_removed_item_fail_the_gate(self):
        for before in ("PASS", "FAIL", None):
            self.assertEqual(verdict(before, "ERROR"), "avaliador não executou")
        self.assertEqual(verdict("PASS", None), "item removido da suíte")


if __name__ == "__main__":
    unittest.main()
