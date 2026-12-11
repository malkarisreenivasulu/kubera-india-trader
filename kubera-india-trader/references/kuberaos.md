# KuberaOS bridge

`kubera-request` generates the established `TechnicalSnapshotRequest` shape: symbol, timeframe and candles with timestamp/open/high/low/close/volume. It is an input artifact, not a new route or execution hook.

```sh
python3 kubera-india-trader/scripts/kubera.py kubera-request examples/synthetic-session.json --interval 60 --output /tmp/kubera-snapshot-request.json
```

For an already running local KuberaOS instance, the user can review and send the file to its existing analysis endpoint:

```sh
curl --fail --silent --show-error http://127.0.0.1:8000/api/v1/quant/technical-snapshot \
  -H 'Content-Type: application/json' --data-binary @/tmp/kubera-snapshot-request.json
```

No KuberaOS server is started by the skill. Rule-based warnings in the response remain authoritative. KuberaOS is a separate private workspace and is not included in the public repository. Never copy its environment files, broker credentials, personal data, SSH configuration or trading logs into this skill repo.
