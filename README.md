# Kubera India Trader

Indian equity research skills with **Jainam XTS + ProTrade v2**, deterministic trend studies, ATR risk reviews, chronological holdout replay, and a **KuberaOS** analysis bridge.

A maintained extension of [niftytrader36/india-day-trader-skill](https://github.com/niftytrader36/india-day-trader-skill), originally based on [Jake Schincariol's day-trader-skill](https://github.com/Jakeschincariol/day-trader-skill). MIT; upstream attribution is preserved. This is an independent community project, not affiliated with or endorsed by Jainam, NSE, the upstream authors or any broker.

**No profitability is established. New Jainam tools are read-only and cannot place, modify or cancel an order.** The inherited Kite-specific manual broker workflow is separate. No live process is started by installing this pack.

## What is new

| Addition | Observable behavior |
| --- | --- |
| Jainam API separation | Distinct XTS and ProTrade v2 routes, credentials and response clocks; TLS verified, redirects rejected |
| Broker candle export | Resolves tradeable NSE EQ for XTS; exports timezone-aware candle files accepted by inherited broker-aware tools |
| Deterministic studies | EMA20/50, Wilder ATR/ADX/DI/RSI, Supertrend10/3 and candle-based session VWAP |
| Data-quality gates | Rejects duplicate, unordered, gapped, invalid or nonfinite bars; excludes forming bars; stale/source/warm-up reasons remain visible |
| ATR risk review | Tick-rounded stop proposals, cost-aware risk/notional sizing and monotone trailing proposals; no broker modifications |
| Reproducible research | Input SHA-256, explicit as-of clock, chronological fixed holdout, next-bar-open fills, adverse slippage and stop-first ambiguity handling |
| KuberaOS bridge | Generates its existing technical-snapshot input JSON without changing core engines or routes |
| Codex + Claude | New `$kubera-india-trader` skill plus the 11 inherited India skills; runnable offline synthetic demo |

These are implemented features, not a claim to be the best or a guaranteed trading edge. See [research assumptions](kubera-india-trader/references/research.md) for material limitations.

## Try it without an account

Python 3.9+; new tools have no third-party Python dependencies.

```sh
git clone https://github.com/malkarisreenivasulu/kubera-india-trader.git
cd kubera-india-trader
python3 kubera-india-trader/scripts/kubera.py doctor
python3 kubera-india-trader/scripts/kubera.py analyze examples/synthetic-session.json --interval 60 --tick 0.05 --as-of 1796969701
python3 kubera-india-trader/scripts/kubera.py replay examples/synthetic-session.json --interval 60
python3 kubera-india-trader/scripts/kubera.py kubera-request examples/synthetic-session.json --interval 60 --output /tmp/kubera-request.json
python3 -B -m unittest discover -s tests -q
```

The example is **synthetic**, deliberately blocked as an unverified live source. Its fixed as-of is 11 December 2026, 11:45:01 IST. Historical results from it have no market-performance significance. Never relabel synthetic/public data as broker data.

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

## Existing Indian-market workflows

The inherited pack provides:

| Skill | Purpose |
| --- | --- |
| `/india-scanner` | Daily and opening-range chart screening |
| `/india-news` | Corporate announcements and news context |
| `/india-entry` | Completed-bar entry timing |
| `/india-exit` | Stop/target planning |
| `/india-timemachine` | Historical and resampling scenarios, not calibrated future odds |
| `/india-risk` | Rule-based risk review |
| `/india-budget` | Position and charge estimates |
| `/india-broker` | Inherited Kite-only manual tickets and explicit approval workflow |
| `/india-alerts` | Local price alerts |
| `/india-analyst` | Quarterly filings analysis |
| `/india-insiders` | Disclosed insider and bulk-deal context |

The original upstream description is: 11 Claude skills for day trading Indian stocks on NSE and BSE: scan thousands of charts, track corporate announcements, time every entry and exit, and replay every outcome before you risk a rupee.

Inherited dated holiday, closing-auction, fee and broker square-off assumptions need current official verification. This fork does not certify them as current rules. The new review/replay tools are separate from those assumptions. [Original usage](UPSTREAM_README.md) and [upstream comparison/provenance](docs/UPSTREAMS.md) document the boundary.

For swing research, [india-swing-trader](https://github.com/niftytrader36/india-swing-trader) is a complementary separate project; its engine is not bundled or represented as implemented here.

## KuberaOS

[Integration guide](kubera-india-trader/references/kuberaos.md). Generate an input artifact for `POST /api/v1/quant/technical-snapshot`; review it before sending it to your own local instance. The public pack does not ship KuberaOS, touch its private configuration or start the automated MIS runner.

## Fine print

Education and tooling, **not financial advice**. Broker/API/data-provider availability, exchange rules, transaction costs, instrument eligibility and session hours vary. Stop-limit orders can remain unfilled; model budgets do not cap real loss. Backtests omit queue priority, exact intrabar paths, corporate-action reconciliation and survivorship-free universe history. Use current authoritative records and supervised manual review.
