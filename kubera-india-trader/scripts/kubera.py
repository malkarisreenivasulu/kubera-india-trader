#!/usr/bin/env python3
"""Research CLI; no order placement, modification, cancellation or login commands."""

import argparse
import json
import os
import tempfile
import time
from datetime import datetime
from pathlib import Path

from exchange import attach, context
from jainam import Jainam, load_private, normalize_protrade, normalize_xts, resolve_eq
from paper import freeze, report, step
from research import IST, bars_from, replay, review, trailing_review


def save(doc, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".research-")
    try:
        with os.fdopen(fd, "w") as out:
            json.dump(doc, out, indent=2, allow_nan=False)
            out.write("\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    for name in ("analyze", "replay", "analysis-export"):
        q = sub.add_parser(name)
        q.add_argument("input", type=Path)
        q.add_argument("--output", type=Path)
        q.add_argument("--interval", type=int, choices=(60, 300, 900), default=300)
        if name in ("analyze", "analysis-export"):
            q.add_argument("--as-of", type=float, default=None, help="Unix UTC seconds; omit for actual now")
        if name == "analyze":
            q.add_argument("--tick", type=float, required=True, help="Today's verified exchange tick")
            q.add_argument("--nse-context", type=Path, help="Optional normalized NSE MCP context file")
            q.add_argument("--capital", type=float, default=100000)
            q.add_argument("--risk-pct", type=float, default=0.25)
            q.add_argument("--max-notional", type=float, default=10000)
        if name != "analysis-export":
            q.add_argument(
                "--cost-bps", type=float, default=10, help="Estimated per side, not current tax rates"
            )
        if name == "replay":
            q.add_argument("--slippage-bps", type=float, default=2)
    q = sub.add_parser("trail-review")
    for name in ("entry", "initial-stop", "current-stop", "best-price", "atr", "tick"):
        q.add_argument("--" + name, type=float, required=True)
    q = sub.add_parser("export")
    q.add_argument("--family", choices=("xts", "protrade"), required=True)
    q.add_argument("--config", type=Path, required=True)
    q.add_argument("--symbol", required=True)
    q.add_argument("--start", required=True, help="XTS formatted start time or ProTrade epoch-ms")
    q.add_argument("--end", required=True)
    q.add_argument("--interval", type=int, choices=(60, 300, 900), default=300)
    q.add_argument("--clock", required=True, choices=("utc", "ist-wall", "epoch-seconds", "epoch-ms"))
    q.add_argument("--token", help="Verified ProTrade NSE equity token; not an authentication token")
    q.add_argument("--output", type=Path, required=True)
    q = sub.add_parser("freeze")
    q.add_argument("--card", type=Path, required=True)
    q.add_argument("--interval", type=int, choices=(60, 300, 900), default=60)
    q.add_argument("--tick", type=float, required=True)
    q.add_argument("--cost-bps", type=float, default=10)
    q.add_argument("--slippage-bps", type=float, default=2)
    q.add_argument("--no-trail", action="store_true")
    q.add_argument(
        "--as-of", type=float, help="Explicit time creates a retrospective DEMO, not a forward study"
    )
    q = sub.add_parser("paper-step")
    q.add_argument("input", type=Path)
    q.add_argument("--card", type=Path, required=True)
    q.add_argument("--journal", type=Path, required=True)
    q.add_argument("--as-of", type=float)
    q = sub.add_parser("paper-report")
    q.add_argument("--journal", type=Path, required=True)
    q.add_argument("--output", type=Path)
    q = sub.add_parser("nse-context")
    q.add_argument("input", type=Path)
    q.add_argument("--symbol", required=True)
    q.add_argument(
        "--observed-at",
        type=float,
        required=True,
        help="Actual MCP receipt time; not a verified exchange price timestamp",
    )
    q.add_argument("--output", type=Path, required=True)
    sub.add_parser("doctor")
    a = p.parse_args(argv)
    if a.command == "doctor":
        result = {
            "python": __import__("sys").version.split()[0],
            "network_called": False,
            "execution": "MANUAL_REVIEW_ONLY",
            "apis": ["XTS", "ProTrade v2"],
            "credential_values_read": False,
        }
    elif a.command == "freeze":
        result = freeze(a.card, a.interval, a.cost_bps, a.slippage_bps, not a.no_trail, a.as_of, a.tick)
    elif a.command == "paper-step":
        result = step(json.loads(a.card.read_text()), json.loads(a.input.read_text()), a.journal, a.as_of)
    elif a.command == "paper-report":
        result = report(a.journal)
    elif a.command == "nse-context":
        result = context(json.loads(a.input.read_text()), a.symbol, a.observed_at)
    elif a.command == "trail-review":
        result = trailing_review(a.entry, a.initial_stop, a.current_stop, a.best_price, a.atr, a.tick)
    elif a.command == "export":
        if a.config.expanduser().resolve() == a.output.expanduser().resolve():
            raise ValueError("Output cannot overwrite credential file")
        if not a.symbol or any(c not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789&_.-" for c in a.symbol):
            raise ValueError("Use an exact NSE equity symbol")
        client = Jainam(load_private(a.config), a.family)
        if a.family == "xts":
            if a.clock not in ("utc", "ist-wall"):
                raise ValueError("XTS clock must be utc or ist-wall")
            instrument = resolve_eq(client, a.symbol)
            raw = client.read(
                "history",
                params={
                    "exchangeSegment": 1,
                    "exchangeInstrumentID": instrument,
                    "startTime": a.start,
                    "endTime": a.end,
                    "compressionValue": a.interval,
                },
            )
            result = normalize_xts(raw, a.symbol, instrument, a.interval, a.clock)
        else:
            if not a.token:
                raise ValueError("Verified ProTrade instrument --token required")
            raw = client.read(
                "history",
                payload={
                    "token": a.token,
                    "resolution": str(a.interval // 60),
                    "from": a.start,
                    "to": a.end,
                    "exchange": "NSE",
                },
            )
            result = normalize_protrade(raw, a.symbol, a.token, a.interval, a.clock)
        result["retrieved_at"] = int(time.time())
        save(result, a.output)
        print(
            json.dumps(
                {
                    "saved": str(a.output),
                    "source": result["source"],
                    "candles": len(result["data"]["candles"]),
                }
            )
        )
        return 0
    else:
        doc = json.loads(a.input.read_text())
        if a.command == "analyze":
            result = review(
                doc,
                time.time() if a.as_of is None else a.as_of,
                a.interval,
                a.tick,
                a.capital,
                a.risk_pct,
                a.max_notional,
                a.cost_bps,
            )
            if a.nse_context:
                result = attach(
                    result, json.loads(a.nse_context.read_text()), time.time() if a.as_of is None else a.as_of
                )
        elif a.command == "replay":
            result = replay(doc, a.interval, a.cost_bps, a.slippage_bps)
        else:
            now = time.time() if a.as_of is None else a.as_of
            bars = [b for b in bars_from(doc, a.interval) if b["time"] + a.interval <= now]
            if len(bars) < 2:
                raise ValueError("Need two completed candles for analysis export")
            result = {
                "symbol": doc.get("symbol"),
                "timeframe": str(a.interval // 60) + "m",
                "candles": [
                    dict(
                        timestamp=datetime.fromtimestamp(b["time"], IST).isoformat(),
                        **{k: v for k, v in b.items() if k != "time"},
                    )
                    for b in bars
                ],
            }
    if getattr(a, "output", None):
        save(result, a.output)
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:  # CLI errors must never echo tokens or broker response bodies
        raise SystemExit(
            "KUBERA_RESEARCH_BLOCKED: invalid data/configuration or broker request failed. Check private settings and documented clocks; no order was sent."
        ) from None
