import contextlib
import unittest
from unittest.mock import patch
from fleet import ready_pods, verify_fleet


def pod(name, uid, ready=True, deleting=False):
    return {"metadata": {"name": name, "uid": uid, **({"deletionTimestamp": "now"} if deleting else {})},
            "status": {"phase": "Running", "conditions": [{"type": "Ready", "status": "True" if ready else "False"}]}}


class FleetTests(unittest.TestCase):
    def test_active_replica_validation(self):
        a, b = pod("a", "1"), pod("b", "2")
        self.assertEqual(ready_pods({"items": [a, b, pod("old","3",deleting=True)]}, 2), {"a":"1","b":"2"})
        for listing in [[a], [a,a], [a,pod("b","1")], [a,pod("b","2",False)], [a,b,pod("c","3")]]:
            with self.assertRaises(ValueError): ready_pods({"items": listing}, 2)

    def run_gate(self, readings, snapshots=None):
        stable = {"a":"1","b":"2"}
        with patch("fleet.list_pods", side_effect=snapshots or [stable,stable]), \
             patch("fleet.forwarded", side_effect=lambda name: contextlib.nullcontext(12345)), \
             patch("fleet.probe", side_effect=readings):
            return verify_fleet("new", 50, count=2)

    def test_every_replica_must_pass(self):
        self.assertTrue(self.run_gate([("ok",10)]*4)["summary"]["pass"])
        failed = self.run_gate([("ok",10)]*3+[("revision_mismatch",10)])
        self.assertEqual(failed["summary"]["reason"],"replica_gate_failed")
        self.assertEqual(failed["replicas"]["b"]["summary"]["errors"],1)
        self.assertFalse(self.run_gate([("ok",10)]*3+[("ok",100)])["summary"]["pass"])

    def test_churn_and_collection_failure(self):
        changed = self.run_gate([("ok",10)]*4,[{"a":"1","b":"2"},{"a":"1","b":"4"}])
        self.assertEqual(changed["summary"]["reason"],"replica_set_changed")
        with patch("fleet.list_pods",side_effect=ValueError):
            self.assertFalse(verify_fleet("new",50)["summary"]["pass"])

    def test_invalid_latency_rejected(self):
        with self.assertRaises(ValueError): verify_fleet("new",float("nan"))


if __name__ == "__main__": unittest.main()
