"""Saved MCP fixtures only; no NSE network calls."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kubera-india-trader/scripts"))
from exchange import attach, context  # noqa: E402


class NSETests(unittest.TestCase):
    def raw(self):
        return {
            "info": {"symbol": "DEMO"},
            "metadata": {"series": "EQ"},
            "priceInfo": {"lowerCP": 90, "upperCP": 110},
            "securityInfo": {"tickSize": 0.05},
        }

    def test_structured_and_text(self):
        a = context({"structuredContent": self.raw()}, "DEMO", 1000)
        b = context({"content": [{"type": "text", "text": json.dumps(self.raw())}]}, "DEMO", 1000)
        self.assertEqual(a, b)
        self.assertFalse(a["execution_grade"])

    def test_mismatched_symbol(self):
        with self.assertRaises(ValueError):
            context(self.raw(), "OTHER", 1000)

    def test_tool_error(self):
        with self.assertRaises(ValueError):
            context({"isError": True}, "DEMO", 1000)

    def test_circuit_range(self):
        raw = self.raw()
        raw["priceInfo"]["lowerCP"] = 120
        with self.assertRaises(ValueError):
            context(raw, "DEMO", 1000)

    def test_context_never_promotes_blocked_source(self):
        r = {
            "symbol": "DEMO",
            "status": "BLOCKED",
            "reasons": ["UNVERIFIED_OR_DELAYED_SOURCE"],
            "warnings": [],
        }
        self.assertEqual(attach(r, context(self.raw(), "DEMO", 1000), 1001)["status"], "BLOCKED")

    def test_stale_context(self):
        r = {"symbol": "DEMO", "status": "WATCH", "reasons": [], "warnings": []}
        self.assertIn("STALE_EXCHANGE_CONTEXT", attach(r, context(self.raw(), "DEMO", 1000), 1400)["reasons"])

    def test_non_eq_context(self):
        raw = self.raw()
        raw["metadata"]["series"] = "BE"
        r = {"symbol": "DEMO", "status": "WATCH", "reasons": [], "warnings": []}
        self.assertIn(
            "EXCHANGE_SERIES_NOT_CONFIRMED_EQ", attach(r, context(raw, "DEMO", 1000), 1001)["reasons"]
        )

    def test_edited_normalized_metadata_rejected(self):
        for change in (
            {"tick_size": -1},
            {"lower_circuit": 120, "upper_circuit": 100},
            {"execution_grade": True},
        ):
            doc = context(self.raw(), "DEMO", 1000)
            doc.update(change)
            review = {"symbol": "DEMO", "status": "WATCH", "reasons": [], "warnings": []}
            with self.assertRaises(ValueError):
                attach(review, doc, 1001)


if __name__ == "__main__":
    unittest.main()
