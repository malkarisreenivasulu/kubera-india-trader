"""Deterministic closed-bar research. No broker execution, predictions or fitting."""

import hashlib
import json
import math
from datetime import datetime, timedelta, timezone
from decimal import ROUND_FLOOR, Decimal

IST = timezone(timedelta(hours=5, minutes=30))


def number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError("Finite JSON number required")
    return value


def bars_from(doc, interval=300):
    if interval not in (60, 300, 900):
        raise ValueError("Supported intervals: 60, 300, 900 seconds")
    if not isinstance(doc, dict) or not isinstance(doc.get("data"), dict):
        raise ValueError("Expected normalized candle object")
    if doc.get("interval_seconds", interval) != interval:
        raise ValueError("Interval metadata does not match requested compression")
    rows = doc["data"].get("candles", [])
    if not rows:
        raise ValueError("Missing data.candles")
    out = []
    for row in rows:
        if len(row) < 6:
            raise ValueError("Require date, OHLC and volume")
        dt = datetime.fromisoformat(str(row[0]).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            raise ValueError("Candle timezone must be explicit")
        t = dt.timestamp()
        values = [number(v) for v in row[1:6]]
        o, h, low_value, c, v = values
        if (
            t != int(t)
            or int(t) % interval
            or min(o, h, low_value, c) <= 0
            or v < 0
            or not low_value <= min(o, c) <= max(o, c) <= h
        ):
            raise ValueError("Invalid candle/grid")
        if out:
            delta = t - out[-1]["time"]
            same_day = dt.astimezone(IST).date() == datetime.fromtimestamp(out[-1]["time"], IST).date()
            if delta <= 0 or (same_day and delta != interval):
                raise ValueError("Duplicate, unordered or missing candles")
        out.append(dict(time=int(t), open=o, high=h, low=low_value, close=c, volume=v))
    return out


def smooth(values, n=14, alpha=None):
    out = [None] * len(values)
    if len(values) >= n:
        x = sum(values[:n]) / n
        out[n - 1] = x
        for i in range(n, len(values)):
            x += (alpha if alpha is not None else 1 / n) * (values[i] - x)
            out[i] = x
    return out


def indicators(bars):
    if not bars:
        raise ValueError("No bars")
    closes = [b["close"] for b in bars]
    tr, up, down, gains, losses = [], [], [], [], []
    for p, b in zip(bars, bars[1:]):
        tr.append(max(b["high"] - b["low"], abs(b["high"] - p["close"]), abs(b["low"] - p["close"])))
        u, d = b["high"] - p["high"], p["low"] - b["low"]
        up.append(u if u > d and u > 0 else 0)
        down.append(d if d > u and d > 0 else 0)
        gains.append(max(b["close"] - p["close"], 0))
        losses.append(max(p["close"] - b["close"], 0))
    atr, pos, neg = smooth(tr), smooth(up), smooth(down)
    plus, minus, dx = [None], [None], []
    for a, p, m in zip(atr, pos, neg):
        if a is None:
            plus.append(None)
            minus.append(None)
        else:
            p, m = (100 * p / a, 100 * m / a) if a else (0, 0)
            plus.append(p)
            minus.append(m)
            dx.append(100 * abs(p - m) / (p + m) if p + m else 0)
    adx = [None] * min(14, len(bars)) + smooth(dx)
    rsi = [None]
    for g, low_value in zip(smooth(gains), smooth(losses)):
        rsi.append(
            None
            if g is None
            else 50
            if not g and not low_value
            else 100
            if not low_value
            else 100 - 100 / (1 + g / low_value)
        )
    st_atr = smooth([bars[0]["high"] - bars[0]["low"]] + tr, 10)
    upper = lower = previous_st = None
    directions, st = [], []
    for i, b in enumerate(bars):
        if st_atr[i] is None:
            directions.append(None)
            st.append(None)
            continue
        middle = (b["high"] + b["low"]) / 2
        bu, bl = middle + 3 * st_atr[i], middle - 3 * st_atr[i]
        if upper is None:
            upper, lower, previous_st = bu, bl, bu
            directions.append(-1)
            st.append(bu)
            continue
        old_upper = upper
        upper = bu if bu < upper or closes[i - 1] > upper else upper
        lower = bl if bl > lower or closes[i - 1] < lower else lower
        bull = b["close"] > upper if previous_st == old_upper else b["close"] >= lower
        previous_st = lower if bull else upper
        directions.append(1 if bull else -1)
        st.append(previous_st)
    pv = volume = 0
    day = None
    vwap = []
    for b in bars:
        current = datetime.fromtimestamp(b["time"], IST).date()
        if current != day:
            pv = volume = 0
            day = current
        volume += b["volume"]
        pv += (b["high"] + b["low"] + b["close"]) / 3 * b["volume"]
        vwap.append(pv / volume if volume else None)
    return dict(
        ema20=smooth(closes, 20, 2 / 21),
        ema50=smooth(closes, 50, 2 / 51),
        atr14=[None] + atr,
        adx14=adx,
        di_plus=plus,
        di_minus=minus,
        rsi14=rsi,
        supertrend=st,
        supertrend_direction=directions,
        vwap=vwap,
    )


def setup(bars):
    series = indicators(bars)
    latest = {k: v[-1] for k, v in series.items()}
    required = (
        "ema20",
        "ema50",
        "atr14",
        "adx14",
        "di_plus",
        "di_minus",
        "rsi14",
        "vwap",
        "supertrend_direction",
    )
    ready = len(bars) >= 55 and all(latest[k] is not None for k in required)
    watch = ready and (
        bars[-1]["close"] > latest["ema20"] > latest["ema50"]
        and latest["adx14"] >= 25
        and latest["di_plus"] > latest["di_minus"]
        and 55 <= latest["rsi14"] < 70
        and latest["supertrend_direction"] == 1
        and bars[-1]["close"] > latest["vwap"]
    )
    return ("WATCH" if watch else "WAIT"), latest


def review(doc, now, interval=300, tick=0.05, capital=100000, risk_pct=0.25, max_notional=10000, cost_bps=10):
    for value in (now, tick, capital, risk_pct, max_notional, cost_bps):
        number(value)
    if tick <= 0 or capital <= 0 or max_notional <= 0 or not 0 < risk_pct <= 1 or cost_bps < 0:
        raise ValueError("Invalid risk settings")
    bars = [b for b in bars_from(doc, interval) if b["time"] + interval <= now]
    today = datetime.fromtimestamp(now, IST).date()
    bars = [b for b in bars if datetime.fromtimestamp(b["time"], IST).date() == today]
    reasons = []
    if not bars:
        reasons.append("NO_COMPLETED_SESSION_BARS")
    elif now - bars[-1]["time"] - interval > 90:
        reasons.append("STALE_BARS")
    if bars:
        first = datetime.fromtimestamp(bars[0]["time"], IST)
        if first.hour * 60 + first.minute != 555:
            reasons.append("PARTIAL_SESSION_COVERAGE")
    local = datetime.fromtimestamp(now, IST)
    minute = local.hour * 60 + local.minute
    if local.weekday() >= 5 or not 555 <= minute < 840:
        reasons.append("OUTSIDE_ENTRY_WINDOW")
    if doc.get("source") not in ("jainam_xts", "jainam_protrade", "broker"):
        reasons.append("UNVERIFIED_OR_DELAYED_SOURCE")
    state, latest = setup(bars) if bars else ("WAIT", {})
    if len(bars) < 55:
        reasons.append("INDICATOR_WARMUP")
    elif latest.get("vwap") is None:
        reasons.append("VWAP_UNAVAILABLE")
    plan = None
    if state == "WATCH" and not reasons:
        entry = bars[-1]["close"]
        distance = max(2 * latest["atr14"], entry * 0.003)
        stop = float(
            (Decimal(str(entry - distance)) / Decimal(str(tick))).to_integral_value(rounding=ROUND_FLOOR)
            * Decimal(str(tick))
        )
        risk = entry - stop
        if stop <= 0 or risk > entry * 0.01:
            reasons.append("ATR_OR_TICK_RISK_TOO_WIDE")
        else:
            budget = capital * risk_pct / 100
            estimated_cost = entry * 2 * cost_bps / 10000
            qty = min(int(budget / (risk + estimated_cost)), int(max_notional / entry))
            plan = dict(
                entry_reference=entry,
                stop_review=stop,
                quantity_review=qty,
                estimated_round_trip_cost=estimated_cost * qty,
                risk_budget=budget,
                estimated_stop_loss=(risk + estimated_cost) * qty,
                maximum_loss_guaranteed=False,
                broker_order_placed=False,
            )
            if qty < 1:
                reasons.append("RISK_OR_NOTIONAL_BUDGET_TOO_SMALL")
    digest = hashlib.sha256(
        json.dumps(doc, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()
    return dict(
        schema="kubera.research.v1",
        symbol=doc.get("symbol"),
        status="BLOCKED" if reasons else state,
        reasons=reasons,
        latest=latest,
        plan=plan,
        input_sha256=digest,
        as_of=datetime.fromtimestamp(now, IST).isoformat(),
        execution="MANUAL_REVIEW_ONLY",
        warnings=[
            "Session VWAP is candle-derived, not exact trade VWAP.",
            "Holiday/special-session calendar and today instrument tick/circuits require external verification.",
            "Cost bps are estimates, not a current Indian tax schedule.",
            "WATCH is descriptive confluence, not a probability or order instruction.",
        ],
    )


def trailing_review(entry, initial_stop, current_stop, best_price, atr, tick=0.05):
    for x in (entry, initial_stop, current_stop, best_price, atr, tick):
        number(x)
    if min(entry, initial_stop, current_stop, best_price, atr, tick) <= 0 or initial_stop >= entry:
        raise ValueError("Invalid long stop state")
    risk = entry - initial_stop
    proposed = current_stop
    if best_price - entry >= risk:
        proposed = max(proposed, entry)
    if best_price - entry >= 1.5 * risk:
        proposed = max(proposed, best_price - 2.5 * atr)
    proposed = float(
        (Decimal(str(proposed)) / Decimal(str(tick))).to_integral_value(rounding=ROUND_FLOOR)
        * Decimal(str(tick))
    )
    return dict(
        stop_review=max(current_stop, proposed),
        action="REVIEW_ONLY",
        order_modified=False,
        warning="Best price is not an executable quote; a crossed stop needs fresh broker reconciliation.",
    )


def replay(doc, interval=300, cost_bps=10, slippage_bps=2, split=0.7):
    """Fixed-parameter chronological holdout; next-bar-open fills, stop before target."""
    for x in (cost_bps, slippage_bps, split):
        number(x)
    if cost_bps < 0 or slippage_bps < 0 or not 0 < split < 1:
        raise ValueError("Invalid replay settings")
    bars = bars_from(doc, interval)
    cut = int(len(bars) * split)
    if cut < 55 or len(bars) - cut < 2:
        raise ValueError("Insufficient train/holdout coverage")
    position = None
    results = []
    for i in range(cut, len(bars)):
        b = bars[i]
        local = datetime.fromtimestamp(b["time"], IST)
        if position is None:
            previous = bars[i - 1]
            same_day = datetime.fromtimestamp(previous["time"], IST).date() == local.date()
            if not same_day or local.weekday() >= 5 or not 555 <= local.hour * 60 + local.minute < 840:
                continue
            history = [x for x in bars[:i] if datetime.fromtimestamp(x["time"], IST).date() == local.date()]
            state, latest = setup(history)
            if state != "WATCH":
                continue
            entry = b["open"] * (1 + slippage_bps / 10000)
            distance = max(2 * latest["atr14"], entry * 0.003)
            if distance > entry * 0.01:
                continue
            position = dict(entry=entry, stop=entry - distance, target=entry + 2 * distance, at=b["time"])
        p = position
        exit_price = None
        reason = None
        if b["low"] <= p["stop"]:
            exit_price = min(b["open"], p["stop"])
            reason = "STOP_OR_GAP"
        elif b["high"] >= p["target"]:
            exit_price = p["target"]
            reason = "TARGET"
        next_day = (
            i == len(bars) - 1 or datetime.fromtimestamp(bars[i + 1]["time"], IST).date() != local.date()
        )
        if exit_price is None and (next_day or local.hour * 60 + local.minute + interval // 60 >= 890):
            exit_price = b["close"]
            reason = "SESSION_END"
        if exit_price is not None:
            exit_price *= 1 - slippage_bps / 10000
            fees = (p["entry"] + exit_price) * cost_bps / 10000
            results.append(
                dict(
                    entry_time=p["at"],
                    exit_time=b["time"],
                    entry=p["entry"],
                    exit=exit_price,
                    net=exit_price - p["entry"] - fees,
                    reason=reason,
                )
            )
            position = None
    equity = peak = drawdown = 0
    for row in results:
        equity += row["net"]
        peak = max(peak, equity)
        drawdown = max(drawdown, peak - equity)
    return dict(
        schema="kubera.replay.v1",
        split_index=cut,
        fitting="NONE_FIXED_PARAMETERS",
        holdout_trades=results,
        net_per_share=equity,
        realized_drawdown_per_share=drawdown,
        open_position_unvalued=position is not None,
        execution="SIMULATED_ONLY",
        assumptions={
            "cost_bps_per_side": cost_bps,
            "slippage_bps_per_side": slippage_bps,
            "stop_before_target": True,
            "fills": "next_bar_open",
            "quantity": 1,
        },
        warnings=[
            "Fixed chronological holdout is not an optimized walk-forward study.",
            "OHLC cannot reproduce stop-limit fills, queue priority or intrabar paths.",
            "Profitability, confidence and live performance are not established.",
        ],
    )
