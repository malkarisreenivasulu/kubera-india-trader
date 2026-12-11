"""Offline research, adapter boundaries and conservative replay regression tests."""

import copy
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

SCRIPTS = Path(__file__).resolve().parents[1] / "kubera-india-trader/scripts"
sys.path.insert(0, str(SCRIPTS))
import jainam as j  # noqa: E402 -- isolated skill scripts live outside packages
import kubera as cli  # noqa: E402
import research as r  # noqa: E402


def fixture(n=100, source="broker"):
    start = datetime(2026, 12, 11, 9, 15, tzinfo=r.IST)
    rows = [[(start + timedelta(minutes=i)).isoformat(), 100.0, 100.1, 99.9, 100.0, 100.0] for i in range(n)]
    return dict(symbol="DEMO", source=source, interval_seconds=60, data={"candles": rows})


class QualityTests(unittest.TestCase):
    def setUp(self):
        self.doc = fixture()
        self.now = datetime(2026, 12, 11, 10, 55, tzinfo=r.IST).timestamp()

    def review(self, d=None, now=None):
        return r.review(d or self.doc, self.now if now is None else now, 60, 0.05)

    def test_flat_indicators(self):
        latest = r.setup(r.bars_from(self.doc, 60))[1]
        self.assertEqual(latest["rsi14"], 50)
        self.assertEqual(latest["adx14"], 0)
        self.assertAlmostEqual(latest["atr14"], 0.2)
        self.assertAlmostEqual(latest["vwap"], 100)

    def test_source_blocked(self):
        self.doc["source"] = "synthetic"
        self.assertIn("UNVERIFIED_OR_DELAYED_SOURCE", self.review()["reasons"])

    def test_stale(self):
        self.assertIn("STALE_BARS", self.review(now=self.now + 300)["reasons"])

    def test_partial_open(self):
        self.doc["data"]["candles"] = self.doc["data"]["candles"][20:]
        self.assertIn("PARTIAL_SESSION_COVERAGE", self.review()["reasons"])

    def test_no_vwap(self):
        for row in self.doc["data"]["candles"]:
            row[5] = 0
        self.assertIn("VWAP_UNAVAILABLE", self.review()["reasons"])

    def test_warmup(self):
        self.assertIn("INDICATOR_WARMUP", self.review(fixture(20))["reasons"])

    def test_interval_mismatch(self):
        self.doc["interval_seconds"] = 300
        with self.assertRaises(ValueError):
            r.bars_from(self.doc, 60)

    def test_timezone_required(self):
        self.doc["data"]["candles"][0][0] = "2026-12-11T09:15:00"
        with self.assertRaises(ValueError):
            r.bars_from(self.doc, 60)

    def test_bad_candles(self):
        for mutation in ("duplicate", "gap", "nan", "range", "negative-volume"):
            d = copy.deepcopy(self.doc)
            rows = d["data"]["candles"]
            if mutation == "duplicate":
                rows.insert(1, list(rows[0]))
            if mutation == "gap":
                rows.pop(3)
            if mutation == "nan":
                rows[0][1] = float("nan")
            if mutation == "range":
                rows[0][2] = 50
            if mutation == "negative-volume":
                rows[0][5] = -1
            with self.assertRaises(ValueError):
                r.bars_from(d, 60)

    def test_forming_bar_excluded(self):
        result = self.review(now=self.now - 30)
        prefix = copy.deepcopy(self.doc)
        prefix["data"]["candles"].pop()
        self.assertEqual(result["latest"], self.review(prefix, now=self.now - 30)["latest"])

    def test_close_blocks_entry(self):
        self.assertIn(
            "OUTSIDE_ENTRY_WINDOW",
            self.review(now=datetime(2026, 12, 11, 14, 0, tzinfo=r.IST).timestamp())["reasons"],
        )

    def test_tick_can_exceed_risk(self):
        with patch.object(r, "setup", return_value=("WATCH", {"atr14": 0.01, "vwap": 100})):
            result = r.review(self.doc, self.now, 60, 7)
        self.assertIn("ATR_OR_TICK_RISK_TOO_WIDE", result["reasons"])

    def test_costs_and_notional_budget(self):
        with patch.object(r, "setup", return_value=("WATCH", {"atr14": 0.1, "vwap": 99})):
            result = r.review(
                self.doc, self.now, 60, 0.05, capital=10000, risk_pct=0.25, max_notional=1000, cost_bps=10
            )
        self.assertLessEqual(result["plan"]["estimated_stop_loss"], 25)
        self.assertLessEqual(result["plan"]["quantity_review"] * 100, 1000)
        self.assertFalse(result["plan"]["broker_order_placed"])

    def test_trailing_monotone(self):
        a = r.trailing_review(100, 99, 99, 102, 1, 0.05)
        b = r.trailing_review(100, 99, a["stop_review"], 102, 10, 0.05)
        self.assertGreaterEqual(b["stop_review"], a["stop_review"])
        self.assertFalse(b["order_modified"])


class ReplayTests(unittest.TestCase):
    def test_stop_first_and_entry_uses_next_open(self):
        d = fixture()
        d["data"]["candles"][70][1:5] = [100, 102, 98, 101]
        with patch.object(r, "setup", return_value=("WATCH", {"atr14": 0.1})) as setup:
            report = r.replay(d, 60, cost_bps=0, slippage_bps=0)
        trade = report["holdout_trades"][0]
        self.assertEqual(trade["entry"], 100)
        self.assertEqual(trade["reason"], "STOP_OR_GAP")
        self.assertAlmostEqual(trade["exit"], 99.7)
        first_history = setup.call_args_list[0].args[0]
        self.assertLess(first_history[-1]["time"], trade["entry_time"])

    def test_gap_worse_and_costs_reduce_profit(self):
        d = fixture()
        d["data"]["candles"][71][1:5] = [98, 98.2, 97, 98]
        with patch.object(r, "setup", return_value=("WATCH", {"atr14": 0.1})):
            gross = r.replay(d, 60, 0, 0)
            net = r.replay(d, 60, 10, 2)
        self.assertEqual(gross["holdout_trades"][0]["exit"], 98)
        self.assertLess(net["net_per_share"], gross["net_per_share"])

    def test_entry_bar_target_and_final_close(self):
        d = fixture()
        d["data"]["candles"][70][2] = 101
        with patch.object(r, "setup", return_value=("WATCH", {"atr14": 0.1})):
            result = r.replay(d, 60, 0, 0)
        self.assertEqual(result["holdout_trades"][0]["reason"], "TARGET")
        self.assertFalse(result["open_position_unvalued"])

    def test_not_enough_holdout(self):
        with self.assertRaises(ValueError):
            r.replay(fixture(20), 60)


class AdapterTests(unittest.TestCase):
    def config(self):
        return dict(
            interactive_url="https://broker.example/interactive",
            interactive_token="synthetic",
            marketdata_url="https://broker.example/apimarketdata",
            marketdata_token="synthetic",
        )

    def test_mutations_not_allowed(self):
        request = Mock()
        for family in ("xts", "protrade"):
            api = j.Jainam(self.config(), family, request)
            for op in ("place_order", "modify", "cancel", "login", "logout", "/orders"):
                with self.assertRaises(j.BrokerError):
                    api.read(op)
        request.assert_not_called()

    def test_xts_quotes_is_post_read(self):
        request = Mock(return_value={"type": "success", "result": {"listQuotes": []}})
        api = j.Jainam(self.config(), request=request)
        api.read("quotes", payload={"instruments": []})
        self.assertEqual(request.call_args.args[0], "POST")
        self.assertTrue(request.call_args.args[1].endswith("/instruments/quotes"))

    def test_tls_and_userinfo(self):
        for url in (
            "http://broker.example",
            "https://name:pass@broker.example",
            "https://broker.example?token=x",
        ):
            c = self.config()
            c["marketdata_url"] = url
            request = Mock()
            with self.assertRaises(j.BrokerError):
                j.Jainam(c, request=request).read("search")
            request.assert_not_called()

    def test_no_redirect(self):
        self.assertIsNone(j.NoRedirect().redirect_request(None, None, 302, "", {}, "https://evil.example"))

    def test_clock_conversion(self):
        stamp = int(datetime(2026, 12, 11, 9, 15, tzinfo=r.IST).timestamp())

        def raw(t):
            return {"dataReponse": str(t) + "|100|101|99|100|10|0"}

        utc = j.normalize_xts(raw(stamp), "DEMO", 1, 60, "utc")
        wall = j.normalize_xts(raw(stamp + 19800), "DEMO", 1, 60, "ist-wall")
        self.assertEqual(utc["data"], wall["data"])
        pro = j.normalize_protrade(
            {"t": [stamp * 1000], "o": [100], "h": [101], "l": [99], "c": [100], "v": [10]},
            "DEMO",
            "1",
            60,
            "epoch-ms",
        )
        self.assertEqual(utc["data"], pro["data"])

    def test_protrade_unknown_shape(self):
        with self.assertRaises(j.BrokerError):
            j.normalize_protrade({"surprise": []}, "DEMO", "1", 60, "epoch-seconds")

    def test_broker_rejection_redacted(self):
        with self.assertRaisesRegex(j.BrokerError, "^BROKER_RESPONSE$"):
            j.Jainam(
                self.config(), request=Mock(return_value={"type": "error", "description": "sensitive"})
            ).read("history")

    def test_private_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "secret.json"
            p.write_text("{}")
            p.chmod(0o644)
            if os.name == "posix":
                with self.assertRaises(j.BrokerError):
                    j.load_private(p)
            p.chmod(0o600)
            self.assertEqual(j.load_private(p), {})


class CLITests(unittest.TestCase):
    def test_bridge_filters_future_and_produces_schema(self):
        with tempfile.TemporaryDirectory() as d:
            inp = Path(d) / "bars.json"
            out = Path(d) / "request.json"
            inp.write_text(json.dumps(fixture()))
            now = int(datetime(2026, 12, 11, 10, 15, tzinfo=r.IST).timestamp()) + 30
            with patch("builtins.print"):
                cli.main(
                    [
                        "analysis-export",
                        str(inp),
                        "--interval",
                        "60",
                        "--as-of",
                        str(now),
                        "--output",
                        str(out),
                    ]
                )
            payload = json.loads(out.read_text())
            self.assertEqual(len(payload["candles"]), 60)
            self.assertIn("timestamp", payload["candles"][0])
            self.assertNotIn("time", payload["candles"][0])

    def test_doctor_no_network(self):
        with patch("builtins.print") as printer, patch.object(j, "transport") as transport:
            cli.main(["doctor"])
            transport.assert_not_called()
        self.assertIn("credential_values_read", printer.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
