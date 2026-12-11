---
name: kubera-india-trader
description: Research Indian equity intraday setups using Jainam XTS or ProTrade candles, review ATR risk and trailing stops, freeze rules for forward paper studies, import saved NSE MCP context, replay after estimated costs, and prepare portable OHLCV exports. Use for broker-data validation and reproducible decision support; this skill does not execute orders.
---

# Kubera India Trader

Use this skill for Indian equity research with explicit source, clock and risk context. The executable tools are standard-library Python 3.9+. Resolve `scripts/kubera.py` relative to this file, not the user's working directory. Data/output paths belong to the user, outside the installed skill. Run `doctor` before troubleshooting the environment.

```sh
python3 scripts/kubera.py doctor
python3 scripts/kubera.py analyze INPUT.json --interval 300 --tick VERIFIED_TICK
python3 scripts/kubera.py replay INPUT.json --interval 300 --cost-bps ESTIMATE --slippage-bps ESTIMATE
python3 scripts/kubera.py analysis-export INPUT.json --output REQUEST.json
```

`VERIFIED_TICK` and `ESTIMATE` are placeholders requiring actual verified input, not shell-ready values. Use the runnable synthetic example in the repository README when no broker data is available; label it synthetic.

## Data first

Read [Jainam adapters](references/jainam.md) for exports. XTS sessions and Jainam ProTrade v2 sessions are different: never reuse one API's credentials, tokens, paths or clocks for the other. Tokens stay in private external files. There are no login, order placement, modification or cancellation commands. Broker failures stop the export; do not substitute public prices without changing the source label.

Normalized candle files use explicit timezone ISO dates, OHLCV, source and symbol. Exported files also record instrument identity, interval, response clock and retrieval time. Validation rejects missing/duplicate/out-of-order candles, nonfinite data, crossed OHLC ranges and malformed time grids. A forming candle never contributes to a review. The input SHA-256 and as-of time make each review reproducible.

## Review, not execution

The deterministic confluence uses EMA20/50, Wilder RSI/ATR/ADX/DI, Supertrend10/3 and candle-derived session VWAP. WATCH means those conditions agree; it is not a forecast or a buy instruction. Report BLOCKED reasons before narrative interpretation. Missing warm-up or unavailable VWAP is meaningful. Do not suppress warnings to improve a score.

Obtain today's tick and price bands from the broker/exchange. The tools do not establish MIS entitlement, circuit eligibility, corporate-action adjustments, holidays or special-session hours. Normal entry-window filtering is weekdays 09:15-14:00 IST; holiday/special-session verification remains external. Public/Yahoo data is suitable for research and must not be described as execution-grade live data.

`trail-review` returns a monotone stop proposal for an existing long state, never an order update. At +1R it proposes gross breakeven, and from +1.5R considers a 2.5 ATR Chandelier stop. Breakeven excludes fees; quotes can gap and stop-limit orders may not fill. Show the proposal, assumptions and current protection uncertainty. This skill provides no automatic protection service.

For replay interpretation and risk sizing read [research assumptions](references/research.md). Keep the sample split fixed before comparing results. Do not present a synthetic example, in-sample fit, Monte Carlo frequency or historical win rate as a calibrated probability of future profit. No component establishes that this strategy is profitable.

## Frozen studies and NSE context

For a forward paper study, read [frozen paper rules](references/paper.md). Freeze settings/source hash before observations. Reuse the same card and journal for incremental `paper-step` calls; never rewrite a card to improve observed outcomes. `paper-report` checks the stored event/state/candle registry. Explicit historical clocks create RETROSPECTIVE_DEMO studies. Distinguish those from FORWARD_PAPER results and from actual broker fills. These commands have no network or order hooks.

Use a connected NSE MCP source when available, after discovering its actual read tools. For saved results and receipt-age limitations, read [NSE MCP context](references/nse-mcp.md). There is no bundled/live MCP connection. Never infer exchange freshness or MIS permission from a recent file timestamp or public quote. Normalized context is revalidated and cannot promote blocked source data.

## Exports and research workflows

`analysis-export` writes completed timestamped OHLCV candles for the user's analysis tools. It makes no HTTP request, installs no server and exposes no execution hooks. Use `--as-of` for reproducible historical exports; omit it for the actual current time.

In the full repository, the included `/india-scanner`, `/india-news`, `/india-entry`, `/india-exit`, `/india-timemachine`, `/india-risk`, `/india-budget`, `/india-alerts`, `/india-analyst` and `/india-insiders` provide additional research workflows. Exported Jainam candles can be supplied through their documented `--broker-bars` flags where supported. The included `/india-broker` is a separate Kite-specific manual workflow; it is not a Jainam execution adapter and is not invoked by this skill. Load only the requested workflow. These tools do not require an automated-trading setup.
