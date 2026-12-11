# Kubera India Trader

[![Research tests](https://github.com/malkarisreenivasulu/kubera-india-trader/actions/workflows/ci.yml/badge.svg)](https://github.com/malkarisreenivasulu/kubera-india-trader/actions/workflows/ci.yml) [![MIT license](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Indian equity research skills with **Jainam XTS + ProTrade v2**, deterministic trend studies, ATR risk reviews, chronological holdout replay, and portable analysis exports.

Built for Indian equity research with Jainam data, transparent risk reviews and reproducible analysis. MIT licensed. This is an independent community project, not affiliated with or endorsed by Jainam, NSE or any broker.

**No profitability is established. New Jainam tools are read-only and cannot place, modify or cancel an order.** The separate Kite-specific manual broker workflow is separate. No live process is started by installing this pack.

## Research workbench

| Addition | Observable behavior |
| --- | --- |
| Jainam API separation | Distinct XTS and ProTrade v2 routes, credentials and response clocks; TLS verified, redirects rejected |
| Broker candle export | Resolves tradeable NSE EQ for XTS; exports timezone-aware candle files accepted by broker-aware tools |
| Deterministic studies | EMA20/50, Wilder ATR/ADX/DI/RSI, Supertrend10/3 and candle-based session VWAP |
| Data-quality gates | Rejects duplicate, unordered, gapped, invalid or nonfinite bars; excludes forming bars; stale/source/warm-up reasons remain visible |
| ATR risk review | Tick-rounded stop proposals, cost-aware risk/notional sizing and monotone trailing proposals; no broker modifications |
| Frozen paper studies | Immutable settings/source hash, persisted candles, one-share paper entries and prior-bar ATR trailing |
| Audit reports | Transactional observations, idempotent processing and verification of events, state and candle history |
| NSE MCP context | Import saved tool results with identity/numeric/receipt-age checks; never treat public context as executable prices |
| Reproducible research | Input SHA-256, explicit as-of clock, chronological fixed holdout, next-bar-open fills, adverse slippage and stop-first ambiguity handling |
| Portable analysis export | Generates timestamped OHLCV JSON for user-owned analysis tools |
| Codex + Claude | New `$kubera-india-trader` skill plus the Indian-market workflow collection; runnable offline synthetic demo |

These are implemented features, not a claim to be the best or a guaranteed trading edge. See [research assumptions](kubera-india-trader/references/research.md) for material limitations.

## Try it without an account

Python 3.9+; new tools have no third-party Python dependencies.

```sh
git clone https://github.com/malkarisreenivasulu/kubera-india-trader.git
cd kubera-india-trader
python3 kubera-india-trader/scripts/kubera.py doctor
python3 examples/paper_study_demo.py
python3 kubera-india-trader/scripts/kubera.py analyze examples/synthetic-session.json --interval 60 --tick 0.05 --as-of 1796969701
python3 kubera-india-trader/scripts/kubera.py replay examples/synthetic-session.json --interval 60
python3 kubera-india-trader/scripts/kubera.py analysis-export examples/synthetic-session.json --interval 60 --output /tmp/analysis-export.json
python3 -B -m unittest discover -s tests -q
```

The example is **synthetic**, deliberately blocked as an unverified live source. Its fixed as-of is 11 December 2026, 11:45:01 IST. Historical results from it have no market-performance significance. Never relabel synthetic/public data as broker data.

## From data to an auditable study

```mermaid
flowchart LR
  A[Jainam XTS / ProTrade candles] --> C[Closed-bar validation]
  B[Optional saved NSE MCP context] --> D[Deterministic research review]
  C --> D
  D --> E[Freeze study settings and engine hash]
  E --> F[Forward paper observations]
  F --> G[ATR trail simulation and audit journal]
  G --> H[Review reports / portable exports]
```

[Forward paper guide](kubera-india-trader/references/paper.md): freeze rules before observing new data, process candles repeatedly without duplicate trades, and inspect the hash-linked report. Explicit historical clocks are always labeled RETROSPECTIVE_DEMO. Paper fills are assumptions, not actual broker fills.

[NSE MCP guide](kubera-india-trader/references/nse-mcp.md): supply saved exchange context when an NSE MCP connection is available. The package does not install a server or claim live connectivity. Broker candles remain the source for price studies; public context is never promoted to execution-grade quotes.

## Install the skills

Codex: copy the self-contained skill folder into your skills directory, preserving any existing skills:

```sh
mkdir -p ~/.codex/skills
cp -R kubera-india-trader ~/.codex/skills/kubera-india-trader
```

If that destination already exists, review the update rather than nesting or overwriting it blindly. Invoke `$kubera-india-trader`; reconnect/restart your skill client if it does not discover the new skill immediately. For a project-local install, use `.agents/skills/kubera-india-trader` instead.

Claude Code plugin:

```text
/plugin marketplace add malkarisreenivasulu/kubera-india-trader
/plugin install kubera-india-trader@kubera-india-trader
```

Or copy only the skills you want into `~/.claude/skills/`. Do not overwrite existing installations without reviewing changes.

## Jainam data

Read [API configuration and exports](kubera-india-trader/references/jainam.md). XTS uses an external private Symphony credential file; ProTrade v2 uses a different private user-session file. No real credentials, login helpers, SSH addresses or account identifiers belong in this repository.

Both adapters are fixture-tested. Live account validation, current MIS permissions and ProTrade response variations remain operator checks. Public data providers can fail or be delayed. The new CLI does not silently substitute public prices after a broker failure.

## Research workflows

Available workflows:

| Skill | Purpose |
| --- | --- |
| `/india-scanner` | Daily and opening-range chart screening |
| `/india-news` | Corporate announcements and news context |
| `/india-entry` | Completed-bar entry timing |
| `/india-exit` | Stop/target planning |
| `/india-timemachine` | Historical and resampling scenarios, not calibrated future odds |
| `/india-risk` | Rule-based risk review |
| `/india-budget` | Position and charge estimates |
| `/india-broker` | Kite-only manual tickets and explicit approval workflow |
| `/india-alerts` | Local price alerts |
| `/india-analyst` | Quarterly filings analysis |
| `/india-insiders` | Disclosed insider and bulk-deal context |


Holiday, closing-auction, fee and broker square-off settings require current official verification. The review/replay tools state their assumptions explicitly.


## Portable exports

`analysis-export` writes completed candles with explicit timestamps and source-independent OHLCV fields for your own analysis tools. It does not start a service or send data to any endpoint. Review its interval and as-of settings before use.

## Fine print

Education and tooling, **not financial advice**. Broker/API/data-provider availability, exchange rules, transaction costs, instrument eligibility and session hours vary. Stop-limit orders can remain unfilled; model budgets do not cap real loss. Backtests omit queue priority, exact intrabar paths, corporate-action reconciliation and survivorship-free universe history. Use current authoritative records and supervised manual review.
