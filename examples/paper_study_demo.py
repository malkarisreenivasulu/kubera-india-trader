#!/usr/bin/env python3
"""Offline synthetic demonstration; output is not a market-performance result."""

import json
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "kubera-india-trader/scripts"))
from paper import freeze, report, step  # noqa: E402


def main():
    doc = json.loads((ROOT / "examples/synthetic-session.json").read_text())
    start = datetime.fromisoformat(doc["data"]["candles"][0][0]).timestamp()
    study = Path(tempfile.mkdtemp(prefix="kubera-paper-demo-"))
    card = freeze(study / "card.json", 60, 10, 2, True, start + 55 * 60, tick=0.05)
    for minute in range(56, len(doc["data"]["candles"]) + 1):
        step(card, doc, study / "journal.sqlite3", as_of=start + minute * 60)
    result = report(study / "journal.sqlite3")
    print(
        json.dumps(
            {
                "mode": result["mode"],
                "study_directory": str(study),
                "events": len(result["events"]),
                "trades": result["state"]["trades"],
                "audit_verified": result["audit_verified"],
                "warning": "Synthetic demonstration only. No broker connected, orders placed or profitability established.",
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
