"""Allowlisted read-only Jainam XTS and ProTrade v2 adapters. Standard library only."""

import json
import os
import stat
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from research import bars_from


class BrokerError(ValueError):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def transport(method, url, headers, payload=None):
    opener = urllib.request.build_opener(NoRedirect())
    req = urllib.request.Request(
        url,
        headers=headers,
        method=method,
        data=json.dumps(payload).encode() if payload is not None else None,
    )
    try:
        with opener.open(req, timeout=15) as response:
            content = response.read(8 * 1024 * 1024 + 1)
            if len(content) > 8 * 1024 * 1024:
                raise BrokerError("RESPONSE_TOO_LARGE")
            return json.loads(content)
    except urllib.error.HTTPError as e:
        raise BrokerError(
            "SESSION_OR_PERMISSION" if e.code in (401, 403) else "HTTP_" + str(e.code)
        ) from None
    except (OSError, ValueError):
        raise BrokerError("CONNECTION_OR_FORMAT") from None


def load_private(path):
    path = Path(path).expanduser()
    if os.name == "posix" and stat.S_IMODE(path.stat().st_mode) & 0o077:
        raise BrokerError("Credential file must have mode 600")
    if path.stat().st_size > 65536:
        raise BrokerError("Invalid credential file")
    return json.loads(path.read_text())


class Jainam:
    ROUTES = {
        "xts": {
            "profile": ("GET", "interactive", "/user/profile"),
            "funds": ("GET", "interactive", "/user/balance"),
            "positions": ("GET", "interactive", "/portfolio/positions"),
            "orders": ("GET", "interactive", "/orders"),
            "search": ("GET", "marketdata", "/search/instruments"),
            "history": ("GET", "marketdata", "/instruments/ohlc"),
            "quotes": ("POST", "marketdata", "/instruments/quotes"),
        },
        "protrade": {
            "profile": ("GET", "protrade", "/omt/api-order-rest/v1/profile/"),
            "funds": ("GET", "protrade", "/omt/api-order-rest/v1/limits/"),
            "positions": ("GET", "protrade", "/omt/api-order-rest/v1/positions"),
            "orders": ("GET", "protrade", "/omt/api-order-rest/v1/orders/book"),
            "history": ("POST", "protrade", "/chart/history"),
        },
    }

    def __init__(self, config, family="xts", request=transport):
        if family not in self.ROUTES:
            raise BrokerError("Unknown API family")
        self.config, self.family, self.request = config, family, request

    def read(self, operation, params=None, payload=None):
        if operation not in self.ROUTES[self.family]:
            raise BrokerError("READ_OPERATION_NOT_ALLOWED")
        method, service, path = self.ROUTES[self.family][operation]
        if self.family == "xts":
            base, token = self.config[service + "_url"], self.config[service + "_token"]
            headers = {"Authorization": token}
        else:
            base, token = "https://protrade.jainam.in", self.config["user_session"]
            headers = {
                "Authorization": token if token.lower().startswith("bearer ") else "Bearer " + token,
                "token": token.removeprefix("Bearer ").removeprefix("bearer "),
                "userId": self.config["user_id"],
                "X-Source": "API",
            }
        u = urllib.parse.urlsplit(base)
        if u.scheme != "https" or not u.hostname or u.username or u.password or u.query or u.fragment:
            raise BrokerError("HTTPS base URL required without userinfo/query/fragment")
        if not isinstance(token, str) or not token.strip() or "\n" in token or "\r" in token:
            raise BrokerError("Session missing or invalid")
        headers.update({"Accept": "application/json", "Content-Type": "application/json"})
        url = base.rstrip("/") + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        doc = self.request(method, url, headers, payload)
        if self.family == "xts":
            if isinstance(doc, list) and len(doc) == 1:
                doc = doc[0]
            if not isinstance(doc, dict) or doc.get("type") != "success" or "result" not in doc:
                raise BrokerError("BROKER_RESPONSE")
            return doc["result"]
        if isinstance(doc, dict) and str(doc.get("status", doc.get("stat", ""))).lower() in (
            "error",
            "failed",
            "not_ok",
            "failure",
        ):
            raise BrokerError("BROKER_RESPONSE")
        return doc


def normalize_xts(result, symbol, instrument, interval, clock="utc"):
    if clock not in ("utc", "ist-wall"):
        raise ValueError("Explicit utc or ist-wall clock required")
    rows = []
    text = result.get("dataReponse") or result.get("dataResponse")
    if not isinstance(text, str) or not text:
        raise BrokerError("Missing XTS OHLC payload")
    for chunk in text.split(","):
        if not chunk.strip():
            continue
        parts = chunk.split("|")
        if len(parts) < 6:
            raise BrokerError("Invalid XTS OHLC fields")
        stamp = int(parts[0]) - (19800 if clock == "ist-wall" else 0)
        values = [float(x) for x in parts[1:6]]
        rows.append([datetime.fromtimestamp(stamp, timezone.utc).isoformat(), *values])
    doc = dict(
        symbol=symbol,
        exchange="NSE",
        source="jainam_xts",
        exchange_instrument_id=instrument,
        interval_seconds=interval,
        clock=clock,
        data={"candles": rows},
    )
    bars_from(doc, interval)
    return doc


def normalize_protrade(result, symbol, token, interval, clock):
    if clock not in ("epoch-seconds", "epoch-ms"):
        raise ValueError("Explicit response epoch unit required")
    d = result.get("data", result)
    if not isinstance(d, dict) or not all(
        isinstance(d.get(k), list) for k in ("t", "o", "h", "l", "c", "v")
    ):
        raise BrokerError(
            "Unsupported ProTrade history: require documented t/o/h/l/c/v arrays; keep raw fixture for adapter review"
        )
    if len({len(d[k]) for k in ("t", "o", "h", "l", "c", "v")}) != 1:
        raise BrokerError("Unequal history arrays")
    rows = []
    for t, o, h, low_value, c, v in zip(*(d[k] for k in ("t", "o", "h", "l", "c", "v"))):
        stamp = float(t) / (1000 if clock == "epoch-ms" else 1)
        rows.append([datetime.fromtimestamp(stamp, timezone.utc).isoformat(), o, h, low_value, c, v])
    doc = dict(
        symbol=symbol,
        exchange="NSE",
        source="jainam_protrade",
        instrument_token=token,
        interval_seconds=interval,
        clock=clock,
        data={"candles": rows},
    )
    bars_from(doc, interval)
    return doc


def resolve_eq(client, symbol):
    rows = client.read("search", params={"searchString": symbol})
    matches = [
        r
        for r in rows
        if r.get("Name") == symbol
        and r.get("Series") == "EQ"
        and str(r.get("ExchangeSegment")) in ("1", "NSECM")
        and r.get("IsTradeable") is True
    ]
    if len(matches) != 1:
        raise BrokerError("Resolve exactly one tradeable NSE EQ instrument")
    return int(matches[0]["ExchangeInstrumentID"])
