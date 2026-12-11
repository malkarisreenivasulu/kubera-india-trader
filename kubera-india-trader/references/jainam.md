# Jainam read-only adapters

Two distinct API families are supported with fixed allowlisted read routes. A POST to the documented quote or chart-history endpoint is a read; there is no generic URL/path operation exposed by the CLI. Redirects are rejected and normal TLS certificate verification remains enabled. No DNS workaround or login automation is installed.

## XTS

External JSON, mode 600 on POSIX, uses the existing Symphony terminal schema: `interactive_url`, `interactive_token`, `marketdata_url`, `marketdata_token`, `client_id`. Never commit that real file. The broker deployment supplies the correct base URLs; XTS's market-data prefix can differ between brokers.

```sh
python3 kubera-india-trader/scripts/kubera.py export --family xts \
  --config "$HOME/.config/symphony-xts-mcp/credentials.json" \
  --symbol POWERGRID --start 'Dec 11 2026 091500' --end 'Dec 11 2026 133000' \
  --interval 300 --clock ist-wall --output /tmp/powergrid-broker.json
```

The symbol is an example, not a recommendation. Exact tradeable NSE EQ identity is resolved through `/search/instruments`. `/instruments/ohlc` OHLC pipe records become timezone-aware normalized candles. `--clock utc` retains Unix UTC epochs; `--clock ist-wall` subtracts 19,800 seconds for deployments whose history epoch encodes IST wall time. Never infer that offset from an apparent market move. It was observed on the user's Jainam deployment, not asserted for every XTS broker.

Known limitation: no streaming/subscription, interactive order mutations, entitlement check or automatic token refresh. Normalized historical candles do not establish current executable bid/ask. Refresh tokens using your existing broker login. No current credentials are needed for offline tests or the demo.

Route contract reference: [official Symphony SDK](https://github.com/symphonyfintech/xts-pythonclient-api-sdk/blob/main/Connect.py). Adapter tests use mocked broker envelopes, not live executions.

## ProTrade Open API v2

Reference: [Jainam developer documentation](https://protrade.jainam.in/open-apidocs/v2/index.html), plus the [Jainam Python SDK](https://github.com/malkarisreenivasulu/jainam-api-python). Private JSON uses `user_id` and `user_session`, compatible with the read-only Jainam MCP configuration. These are not XTS tokens.

The chart route is POST `/chart/history`, with `token`, `resolution` in minutes, `from`/`to` epoch-millisecond request strings, and `exchange: NSE`. `--token` is the day's independently verified instrument token, never an authentication token. Select response units explicitly with `--clock epoch-seconds` or `epoch-ms`. The normalizer supports `t/o/h/l/c/v` arrays at the root or under `data`; unknown envelopes fail rather than invent a mapping. This shape is fixture-tested and must be checked against the account's actual chart response. It is not claimed live-validated.

## Inherited research compatibility

```sh
python3 india-entry/entry.py check POWERGRID --broker-bars /tmp/powergrid-broker.json
```

The new export is `{"data":{"candles":[[ISO_DATE,OPEN,HIGH,LOW,CLOSE,VOLUME],...]},...}`. Existing broker-aware readers accept that candle schema. Match `--interval` to the actual compression, and keep input file timestamps/source labels intact; legacy readers may use file modification time as their as-of reference.
