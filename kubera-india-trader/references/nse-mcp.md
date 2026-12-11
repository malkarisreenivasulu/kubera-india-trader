# Optional NSE MCP context

Use a configured NSE MCP connection for read-only exchange context when available. Discover its actual tools and schemas first; different NSE MCP servers use different method names. Prefer instrument/series metadata, circuit bounds, announcements, market status and calendar context. Do not assume a public quote is current executable bid/ask. Do not pass broker credentials to an NSE MCP server.

This package does **not** bundle, install or start an NSE MCP server. No NSE connector was exposed in the development session. Its implemented integration imports a saved quote-equity result, not an undocumented live API call.

## Supported import

Save the tool's actual JSON output outside this repository. The importer accepts a raw NSE quote-equity object, MCP `structuredContent`, or a single JSON text content block. It expects `info.symbol` (or explicit `symbol`/`metadata.symbol`), optional `metadata.series`, `priceInfo.lowerCP/upperCP`, and an explicitly supplied `securityInfo.tickSize` or root `tickSize`. Unsupported result shapes fail; do not invent missing fields or infer tick size from the last price.

```sh
python3 scripts/kubera.py nse-context NSE_TOOL_RESULT.json --symbol SYMBOL --observed-at ACTUAL_RECEIPT_EPOCH --output /path/outside/repo/nse-context.json
python3 scripts/kubera.py analyze BROKER_CANDLES.json --interval 60 --tick VERIFIED_BROKER_TICK --nse-context /path/outside/repo/nse-context.json
```

Uppercase values are placeholders. Record `ACTUAL_RECEIPT_EPOCH` when the MCP tool really returns, not when an old file is copied. Provider timestamps are retained without asserting their validity. **Receipt-age checks are not exchange freshness verification.** Results always say `execution_grade: false`.

The analyzer rechecks symbol, normalized numbers, ordered circuit bounds, receipt age (five minutes) and EQ series. Stale receipt or unconfirmed EQ status blocks the review. Missing optional tick/circuit values remain unknown and require broker verification. Context cannot promote a synthetic/stale broker review to WATCH, and it never replaces the input candles' source. No MIS permission is inferred.
