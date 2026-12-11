"""Frozen rules and append-only forward paper observations; no broker calls."""

import hashlib
import json
import os
import sqlite3
import time
from datetime import datetime
from decimal import ROUND_FLOOR, Decimal
from pathlib import Path

from research import IST, bars_from, number, setup, trailing_review


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def engine_hash():
    root = Path(__file__).resolve().parent
    return hashlib.sha256((root / "research.py").read_bytes() + (root / "paper.py").read_bytes()).hexdigest()


def freeze(path, interval=60, cost_bps=10, slippage_bps=2, trail=True, as_of=None, tick=0.05):
    for v in (cost_bps, slippage_bps, tick):
        number(v)
    if interval not in (60, 300, 900) or min(cost_bps, slippage_bps) < 0 or tick <= 0:
        raise ValueError("Invalid study assumptions")
    stamp = time.time() if as_of is None else number(as_of)
    if stamp <= 0:
        raise ValueError("Invalid freeze time")
    body = dict(
        schema="kubera.paper-card.v1",
        frozen_at=stamp,
        mode="FORWARD_PAPER" if as_of is None else "RETROSPECTIVE_DEMO",
        strategy="ema-supertrend-rsi-vwap-v1",
        engine_sha256=engine_hash(),
        settings=dict(
            interval=interval,
            cost_bps=cost_bps,
            slippage_bps=slippage_bps,
            trail=bool(trail),
            tick=tick,
            quantity=1,
            max_entries_per_session=1,
            entry_cutoff_ist="14:00",
            close_ist="14:50",
            target_r=2,
        ),
    )
    body["sha256"] = digest(body)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as out:
        json.dump(body, out, indent=2)
        out.write("\n")
        out.flush()
        os.fsync(out.fileno())
    return body


def verify(card):
    body = dict(card)
    actual = body.pop("sha256", None)
    if card.get("schema") != "kubera.paper-card.v1" or actual != digest(body):
        raise ValueError("Study card changed; create a new study instead of editing frozen rules")
    if card.get("engine_sha256") != engine_hash():
        raise ValueError("Research engine changed since freeze; create a new study")
    return card


def event(db, kind, at, payload):
    at = float(at)
    previous = db.execute("SELECT hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
    prev = previous[0] if previous else "0" * 64
    content = dict(kind=kind, at=at, payload=payload, previous=prev)
    current = digest(content)
    db.execute(
        "INSERT INTO events(kind,at,payload,previous,hash) VALUES(?,?,?,?,?)",
        (kind, at, json.dumps(payload, sort_keys=True), prev, current),
    )


def audit(db):
    prev = "0" * 64
    for kind, at, payload, previous, current in db.execute(
        "SELECT kind,at,payload,previous,hash FROM events ORDER BY seq"
    ):
        content = dict(kind=kind, at=at, payload=json.loads(payload), previous=previous)
        if previous != prev or digest(content) != current:
            raise ValueError("Paper event audit chain changed")
        prev = current


def candle_registry(db):
    rows = []
    for stamp, sha, payload in db.execute("SELECT stamp,sha,payload FROM bars ORDER BY stamp"):
        bar = json.loads(payload)
        if bar.get("time") != stamp or digest(bar) != sha:
            raise ValueError("Paper candle registry changed")
        rows.append((stamp, sha))
    return digest(rows)


def step(card, doc, journal, as_of=None):
    verify(card)
    now = time.time() if as_of is None else number(as_of)
    if now < card["frozen_at"] or (card["mode"] == "FORWARD_PAPER" and now > time.time() + 2):
        raise ValueError("Observation cannot precede freeze or use a future forward clock")
    if card["mode"] == "FORWARD_PAPER" and doc.get("source") not in (
        "broker",
        "jainam_xts",
        "jainam_protrade",
    ):
        raise ValueError("Forward paper requires broker-labeled input; synthetic data requires a demo card")
    symbol = doc.get("symbol")
    if (
        not isinstance(symbol, str)
        or not symbol
        or any(c not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789&_.-" for c in symbol)
    ):
        raise ValueError("Exact equity symbol required")
    settings = card["settings"]
    interval = settings["interval"]
    bars = [b for b in bars_from(doc, interval) if b["time"] + interval <= now]
    if not bars:
        raise ValueError("No completed bars to observe")
    path = Path(journal)
    if path.is_symlink():
        raise ValueError("Journal cannot be a symbolic link")
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(path, os.O_CREAT | os.O_WRONLY, 0o600)
    os.close(fd)
    db = sqlite3.connect(path, timeout=10)
    try:
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            "CREATE TABLE IF NOT EXISTS book(id INTEGER PRIMARY KEY,card TEXT,symbol TEXT,source TEXT,state TEXT,state_sha TEXT)"
        )
        db.execute("CREATE TABLE IF NOT EXISTS bars(stamp INTEGER PRIMARY KEY,sha TEXT,payload TEXT)")
        db.execute(
            "CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY,kind TEXT,at REAL,payload TEXT,previous TEXT,hash TEXT)"
        )
        audit(db)
        row = db.execute("SELECT card,symbol,source,state,state_sha FROM book WHERE id=1").fetchone()
        if row:
            if row[:3] != (card["sha256"], symbol, doc.get("source")):
                raise ValueError("Journal belongs to different card/symbol/source")
            state = json.loads(row[3])
            if digest(state) != row[4]:
                raise ValueError("Paper state checksum changed")
            last = db.execute("SELECT hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
            if state.get("event_head") != (last[0] if last else "0" * 64):
                raise ValueError("Paper audit tail changed")
            if state.get("candles_sha256") != candle_registry(db):
                raise ValueError("Paper candle registry changed")
            if now < state["observed_at"]:
                raise ValueError("Observation clock moved backwards")
        else:
            state = dict(position=None, last_bar=None, observed_at=now, entry_days=[], realized=0.0, trades=0)
            event(
                db,
                "STUDY_STARTED",
                now,
                dict(
                    card_sha256=card["sha256"],
                    symbol=symbol,
                    mode=card["mode"],
                    settings=settings,
                    engine_sha256=card["engine_sha256"],
                    frozen_at=card["frozen_at"],
                ),
            )
        new = []
        for b in bars:
            old = db.execute("SELECT sha FROM bars WHERE stamp=?", (b["time"],)).fetchone()
            sha = digest(b)
            if old:
                if old[0] != sha:
                    raise ValueError("Previously observed candle revised; no paper state changed")
            else:
                if state["last_bar"] is not None and b["time"] <= state["last_bar"]:
                    raise ValueError("Late backfill would change observed history")
                db.execute("INSERT INTO bars VALUES(?,?,?)", (b["time"], sha, json.dumps(b)))
                new.append(b)
        # New observations must be contiguous; prior indicator context is persisted.
        existing_last = state["last_bar"]
        if existing_last is not None and new:
            first = new[0]["time"]
            old_day = datetime.fromtimestamp(existing_last, IST).date()
            new_day = datetime.fromtimestamp(first, IST).date()
            if old_day == new_day and first - existing_last != interval:
                raise ValueError("Missing observed minute between snapshots")
        for b in new:
            local = datetime.fromtimestamp(b["time"], IST)
            day = local.date().isoformat()
            day_start = int(local.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
            history = [
                json.loads(row[0])
                for row in db.execute(
                    "SELECT payload FROM bars WHERE stamp>=? AND stamp<? ORDER BY stamp",
                    (day_start, b["time"]),
                )
            ]
            if b["time"] < card["frozen_at"]:
                state["last_bar"] = b["time"]
                continue
            p = state["position"]
            if p and p["day"] != day:
                raise ValueError("Open paper position crossed an unobserved session close")
            catchup = now - b["time"] - interval > 90
            if (
                p is None
                and not catchup
                and day not in state["entry_days"]
                and local.weekday() < 5
                and 555 <= local.hour * 60 + local.minute < 840
            ):
                condition, latest = setup(history) if len(history) >= 55 else ("WAIT", {})
                if (
                    history
                    and datetime.fromtimestamp(history[0]["time"], IST).hour * 60
                    + datetime.fromtimestamp(history[0]["time"], IST).minute
                    != 555
                ):
                    condition = "WAIT"
                if condition == "WATCH":
                    entry = b["open"] * (1 + settings["slippage_bps"] / 10000)
                    distance = max(2 * latest["atr14"], entry * 0.003)
                    stop = float(
                        (Decimal(str(entry - distance)) / Decimal(str(settings["tick"]))).to_integral_value(
                            rounding=ROUND_FLOOR
                        )
                        * Decimal(str(settings["tick"]))
                    )
                    distance = entry - stop
                    if 0 < stop < entry and distance <= entry * 0.01:
                        p = dict(
                            entry=entry,
                            initial_stop=stop,
                            stop=stop,
                            target=entry + 2 * distance,
                            best=entry,
                            day=day,
                            at=b["time"],
                        )
                        state["position"] = p
                        state["entry_days"].append(day)
                        event(
                            db, "PAPER_ENTRY", b["time"], dict(p, catchup=False, fill_model="next_bar_open")
                        )
            if p:
                if settings["trail"] and p["at"] < b["time"] and len(history) >= 15:
                    _, latest = setup(history)
                    if latest.get("atr14"):
                        proposed = trailing_review(
                            p["entry"],
                            p["initial_stop"],
                            p["stop"],
                            p["best"],
                            latest["atr14"],
                            settings["tick"],
                        )["stop_review"]
                        if proposed > p["stop"]:
                            p["stop"] = proposed
                            event(db, "PAPER_TRAIL", b["time"], dict(stop=proposed, catchup=catchup))
                price = reason = None
                if b["low"] <= p["stop"]:
                    price = min(b["open"], p["stop"])
                    reason = "STOP_OR_GAP"
                elif b["high"] >= p["target"]:
                    price = p["target"]
                    reason = "TARGET"
                elif local.hour * 60 + local.minute + interval // 60 >= 890:
                    price = b["close"]
                    reason = "SESSION_END"
                if price is not None:
                    price *= 1 - settings["slippage_bps"] / 10000
                    fees = (p["entry"] + price) * settings["cost_bps"] / 10000
                    net = price - p["entry"] - fees
                    state["realized"] += net
                    state["trades"] += 1
                    state["position"] = None
                    event(
                        db,
                        "PAPER_EXIT",
                        b["time"],
                        dict(entry=p["entry"], exit=price, net=net, reason=reason, catchup=catchup),
                    )
                else:
                    p["best"] = max(p["best"], b["high"])
            state["last_bar"] = b["time"]
        state["candles_sha256"] = candle_registry(db)
        if new:
            event(
                db,
                "BAR_BATCH_OBSERVED",
                now,
                dict(
                    count=len(new),
                    first_bar=new[0]["time"],
                    last_bar=new[-1]["time"],
                    candles_sha256=state["candles_sha256"],
                ),
            )
        state["observed_at"] = now
        state["event_head"] = db.execute("SELECT hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()[0]
        payload = json.dumps(state, sort_keys=True)
        db.execute(
            "INSERT OR REPLACE INTO book VALUES(1,?,?,?,?,?)",
            (card["sha256"], symbol, doc.get("source"), payload, digest(state)),
        )
        db.commit()
        count = db.execute("SELECT count(*) FROM events").fetchone()[0]
        return dict(
            schema="kubera.paper-result.v1",
            mode=card["mode"],
            card_sha256=card["sha256"],
            symbol=symbol,
            new_completed_bars=len(new),
            events=count,
            state=state,
            execution="SIMULATED_ONLY",
            warnings=[
                "Paper fills are OHLC assumptions, not broker fills or executable quotes.",
                "Catch-up bars cannot open new entries; existing exposure is simulated and labeled catchup.",
                "Audit hashes detect accidental changes, not malicious edits by a privileged user.",
                "Paper stops model market-style fills and do not reproduce stop-limit non-fills.",
                "One share, one entry per session; fees/slippage are estimates; no profitability established.",
            ],
        )
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def report(journal):
    from urllib.parse import quote

    path = Path(journal).resolve()
    db = sqlite3.connect("file:" + quote(str(path)) + "?mode=ro", uri=True)
    try:
        audit(db)
        row = db.execute("SELECT card,symbol,source,state,state_sha FROM book WHERE id=1").fetchone()
        if row is None:
            raise ValueError("Paper study has no committed observations")
        state = json.loads(row[3])
        if digest(state) != row[4]:
            raise ValueError("Paper state checksum changed")
        last = db.execute("SELECT hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
        if state.get("event_head") != (last[0] if last else "0" * 64):
            raise ValueError("Paper audit tail changed")
        if state.get("candles_sha256") != candle_registry(db):
            raise ValueError("Paper candle registry changed")
        events = [
            dict(sequence=seq, kind=kind, at=at, payload=json.loads(payload), sha256=sha)
            for seq, kind, at, payload, sha in db.execute(
                "SELECT seq,kind,at,payload,hash FROM events ORDER BY seq"
            )
        ]
        return dict(
            schema="kubera.paper-report.v1",
            mode=events[0]["payload"]["mode"],
            settings=events[0]["payload"]["settings"],
            card_sha256=row[0],
            symbol=row[1],
            source=row[2],
            state=state,
            events=events,
            audit_verified=True,
            execution="SIMULATED_ONLY",
        )
    finally:
        db.close()
