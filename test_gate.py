import sqlite3
import unittest
from unittest.mock import patch
from io import BytesIO

from gate import audit, evaluate, probe


class GateTests(unittest.TestCase):
    def test_nearest_rank(self):
        samples = [("ok", 10)] * 19 + [("ok", 999)]
        self.assertTrue(evaluate(samples, 10)["pass"])
        self.assertFalse(evaluate(samples[1:] + [("ok", 100)], 10)["pass"])

    def test_one_error_blocks(self):
        self.assertFalse(evaluate([("unreachable", 1)], 500)["pass"])

    def test_no_data(self):
        with self.assertRaises(ValueError):
            evaluate([], 50)

    @patch("gate.urlopen")
    def test_stale_release(self, mock):
        mock.return_value = BytesIO(b'{"status":"ok","release":"old"}')
        self.assertEqual(probe("http://localhost", "new")[0], "revision_mismatch")

    def test_history_order(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        for action in ("rejected", "rolled_back"):
            audit(db, "test", action, {})
        self.assertEqual(db.execute("SELECT action FROM releases ORDER BY id").fetchall(),
                         [("rejected",), ("rolled_back",)])
