"""Paper only. All fills synthetic and APIs absent."""

import copy
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kubera-india-trader/scripts"))
import paper as p  # noqa: E402
from research import IST  # noqa: E402


def fixture(n=100):
    start = datetime(2026, 12, 11, 9, 15, tzinfo=IST)
    return {
        "symbol": "DEMO",
        "source": "synthetic",
        "interval_seconds": 60,
        "data": {
            "candles": [
                [(start + timedelta(minutes=i)).isoformat(), 100.0, 100.1, 99.9, 100.0, 100.0]
                for i in range(n)
            ]
        },
    }


class PaperTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.journal = self.root / "study.sqlite3"
        self.doc = fixture()
        self.start = int(datetime(2026, 12, 11, 9, 15, tzinfo=IST).timestamp())
        self.card = p.freeze(self.root / "card.json", 60, 0, 0, True, self.start + 55 * 60, tick=0.05)

    def observe(self, minute, doc=None):
        with patch.object(p, "setup", return_value=("WATCH", {"atr14": 0.1})):
            return p.step(self.card, self.doc if doc is None else doc, self.journal, self.start + minute * 60)

    def test_freeze_exclusive(self):
        with self.assertRaises(FileExistsError):
            p.freeze(self.root / "card.json", as_of=self.start)

    def test_card_changes_rejected(self):
        self.card["settings"]["cost_bps"] = 100
        with self.assertRaises(ValueError):
            self.observe(56)

    def test_engine_changes_rejected(self):
        with patch.object(p, "engine_hash", return_value="modified"):
            with self.assertRaises(ValueError):
                self.observe(56)

    def test_idempotent_and_auditable(self):
        a = self.observe(56)
        b = self.observe(56)
        self.assertEqual(b["new_completed_bars"], 0)
        self.assertEqual(a["events"], b["events"])
        self.assertTrue(p.report(self.journal)["audit_verified"])
        self.assertEqual(a["state"]["position"]["entry"], 100)

    def test_only_one_entry_per_day(self):
        self.observe(56)
        self.doc["data"]["candles"][56][2] = 101
        self.observe(57)
        self.observe(58)
        report = p.report(self.journal)
        self.assertEqual([e["kind"] for e in report["events"]].count("PAPER_ENTRY"), 1)
        self.assertEqual(report["state"]["trades"], 1)
        self.assertIsNone(report["state"]["position"])

    def test_revision_rolls_back(self):
        self.observe(56)
        before = p.report(self.journal)
        revised = copy.deepcopy(self.doc)
        revised["data"]["candles"][3][4] = 100.01
        with self.assertRaises(ValueError):
            self.observe(57, revised)
        self.assertEqual(p.report(self.journal), before)

    def test_source_bound_to_journal(self):
        self.observe(56)
        changed = copy.deepcopy(self.doc)
        changed["source"] = "broker"
        with self.assertRaises(ValueError):
            self.observe(57, changed)

    def test_symbol_bound_to_journal(self):
        self.observe(56)
        changed = copy.deepcopy(self.doc)
        changed["symbol"] = "OTHER"
        with self.assertRaises(ValueError):
            self.observe(57, changed)

    def test_no_catchup_entry(self):
        old = copy.deepcopy(self.doc)
        old["data"]["candles"] = old["data"]["candles"][:56]
        result = self.observe(70, old)
        self.assertIsNone(result["state"]["position"])
        # Current last bar may open; make all eligible bars stale instead.

    def test_no_past_or_future_clock(self):
        with self.assertRaises(ValueError):
            self.observe(54)
        self.observe(57)
        with self.assertRaises(ValueError):
            self.observe(56)

    def test_event_edit_detected(self):
        self.observe(56)
        with closing(sqlite3.connect(self.journal)) as db, db:
            db.execute("UPDATE events SET payload='{}' WHERE seq=1")
        with self.assertRaises(ValueError):
            p.report(self.journal)

    def test_tail_delete_detected(self):
        self.observe(56)
        with closing(sqlite3.connect(self.journal)) as db, db:
            db.execute("DELETE FROM events WHERE seq=(SELECT max(seq) FROM events)")
        with self.assertRaises(ValueError):
            p.report(self.journal)

    def test_state_edit_detected(self):
        self.observe(56)
        with closing(sqlite3.connect(self.journal)) as db, db:
            db.execute("UPDATE book SET state='{}'")
        with self.assertRaises(ValueError):
            p.report(self.journal)

    def test_stop_before_target(self):
        self.doc["data"]["candles"][55][1:5] = [100, 102, 98, 100]
        self.observe(56)
        exits = [e for e in p.report(self.journal)["events"] if e["kind"] == "PAPER_EXIT"]
        self.assertEqual(exits[0]["payload"]["reason"], "STOP_OR_GAP")
        self.assertAlmostEqual(exits[0]["payload"]["exit"], 99.7)

    def test_same_bar_high_cannot_tighten_stop(self):
        self.doc["data"]["candles"][55][2] = 100.4
        result = self.observe(56)
        self.assertAlmostEqual(result["state"]["position"]["stop"], 99.7)
        self.assertNotIn("PAPER_TRAIL", [e["kind"] for e in p.report(self.journal)["events"]])

    def test_forward_rejects_synthetic(self):
        with patch.object(p.time, "time", return_value=self.start + 55 * 60):
            card = p.freeze(self.root / "forward.json", tick=0.05)
            with self.assertRaises(ValueError):
                p.step(card, self.doc, self.journal, self.start + 55 * 60)

    def test_demo_labeled(self):
        self.assertEqual(self.observe(56)["mode"], "RETROSPECTIVE_DEMO")

    def test_forming_bar_not_observed(self):
        self.observe(56)
        with closing(sqlite3.connect(self.journal)) as db, db:
            self.assertEqual(db.execute("SELECT max(stamp) FROM bars").fetchone()[0], self.start + 55 * 60)

    def test_trail_tightens_from_prior_bar_without_loosening(self):
        self.doc["data"]["candles"][55][2] = 100.4
        self.observe(56)
        self.doc["data"]["candles"][56][1:5] = [100.2, 100.5, 100.1, 100.2]
        moved = self.observe(57)
        self.assertGreater(moved["state"]["position"]["stop"], 99.7)
        self.doc["data"]["candles"][57][1:5] = [100.2, 100.5, 100.1, 100.2]
        with patch.object(p, "setup", return_value=("WATCH", {"atr14": 5})):
            expanded = p.step(self.card, self.doc, self.journal, self.start + 58 * 60)
        self.assertGreaterEqual(expanded["state"]["position"]["stop"], moved["state"]["position"]["stop"])

    def test_short_snapshot_recovers_full_indicator_context(self):
        self.doc["data"]["candles"][55][2] = 100.4
        self.observe(56)
        self.doc["data"]["candles"][56][1:5] = [100.2, 100.3, 99.9, 100.1]
        other = self.root / "other.sqlite3"
        with patch.object(p, "setup", return_value=("WATCH", {"atr14": 0.1})):
            p.step(self.card, self.doc, other, self.start + 56 * 60)
        full = self.observe(57)
        short = copy.deepcopy(self.doc)
        short["data"]["candles"] = [short["data"]["candles"][56]]
        with patch.object(p, "setup", return_value=("WATCH", {"atr14": 0.1})):
            partial = p.step(self.card, short, other, self.start + 57 * 60)
        self.assertEqual(full["state"], partial["state"])
        self.assertIsNone(partial["state"]["position"])
        self.assertEqual(p.report(self.journal), p.report(other))

    def test_candle_registry_edit_and_delete_detected(self):
        self.observe(56)
        with closing(sqlite3.connect(self.journal)) as db, db:
            db.execute("UPDATE bars SET sha='edited' WHERE stamp=(SELECT min(stamp) FROM bars)")
        with self.assertRaises(ValueError):
            p.report(self.journal)
        # A separate journal checks deletion, including the state-pinned aggregate.
        other = self.root / "other.sqlite3"
        with patch.object(p, "setup", return_value=("WATCH", {"atr14": 0.1})):
            p.step(self.card, self.doc, other, self.start + 56 * 60)
        with closing(sqlite3.connect(other)) as db, db:
            db.execute("DELETE FROM bars WHERE stamp=(SELECT min(stamp) FROM bars)")
        with self.assertRaises(ValueError):
            p.report(other)


if __name__ == "__main__":
    unittest.main()
