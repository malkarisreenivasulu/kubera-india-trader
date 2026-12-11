# Frozen strategy cards and forward paper observations

This is a simulated research book, not a trading service. It has no broker/API calls. One study journal is bound to one card, symbol and source; it simulates one long share and at most one entry per session.

## Freeze before observing

```sh
python3 scripts/kubera.py freeze --card /path/outside/repo/study.json --interval 60 --tick VERIFIED_TICK --cost-bps ESTIMATE --slippage-bps ESTIMATE
python3 scripts/kubera.py paper-step BROKER_CANDLES.json --card /path/outside/repo/study.json --journal /path/outside/repo/study.sqlite3
python3 scripts/kubera.py paper-report --journal /path/outside/repo/study.sqlite3 --output /path/outside/repo/report.json
```

Replace the uppercase placeholders with actual verified inputs. The card pins settings, a strategy ID, the source-code hash and the actual freeze timestamp. Creation refuses an existing file; later settings/source-code changes block new observations. Keep the card and journal together. Create a new study when updating the research engine; old journals remain readable with `paper-report`. Current exchange holidays, instrument eligibility and actual tick/circuit rules still require separate verification.

Explicit `freeze --as-of EPOCH` always creates **RETROSPECTIVE_DEMO** mode. It cannot be mistaken for a genuine forward study. FORWARD_PAPER cards require broker-labeled input and reject a future observation clock. Source labels/host clocks are not cryptographically authenticated.

## Deterministic paper behavior

The simulator uses only earlier closed candles to decide an entry at the next candle open. It needs 55 current-session bars and opening coverage from 09:15. Costs/slippage are frozen estimates per side. Stop distance is max(2 ATR, 0.3%), tick-rounded; more than 1% distance is skipped. Target is 2R. Entry window ends 14:00 IST; the candle reaching 14:50 closes simulated exposure. Missing session-close coverage with an open paper position blocks the next session rather than inventing an overnight fill.

Trailing is enabled unless `--no-trail` was frozen. It uses **prior-bar** best price/ATR, never the current candle's unknown high. Gross breakeven is considered at +1R and a 2.5 ATR Chandelier stop from +1.5R. The stop cannot loosen. Stop precedes target when both are touched; gaps use the worse open. These are market-style OHLC fill assumptions, not broker stop-limit behavior. Broker queue priority and non-fills are not modeled.

New observations older than 90 seconds cannot create entries. Existing paper exposure can be reconciled through historical catch-up bars, labeled `catchup`; these are simulations, not timely observed/live fills. The book does not automatically close at the end of an arbitrary partial input file, because a subsequent observation may arrive.

## Persistence and audit

SQLite transactions update state, full candles and hash-linked events together. Reprocessing identical bars creates no duplicate entries/exits. Revisions or late backfills that change previously seen history are rejected with rollback. A short rolling snapshot recovers indicator history from persisted candles, so it cannot silently disable trailing. Missing new bars are rejected; no synthetic forward filling.

Events include the frozen settings and engine hash. The state pins both the latest event hash and a digest of the full candle registry. `paper-report` checks state, the event chain, candle values/hashes and missing/deleted rows. This detects accidental corruption; it is not tamper-proof against a privileged user who can rewrite all data and hashes. It reports realized simulated P&L only; open positions and all model limitations remain visible. It establishes neither profitability nor calibrated future odds.
