"""Read-only import of saved NSE MCP quote-equity context, never an execution feed."""

import json
import math


def unwrap(doc):
    if isinstance(doc, dict) and doc.get("isError"):
        raise ValueError("NSE MCP tool returned an error")
    if isinstance(doc, dict) and "structuredContent" in doc:
        doc = doc["structuredContent"]
    elif isinstance(doc, dict) and "content" in doc:
        texts = [r["text"] for r in doc["content"] if r.get("type") == "text"]
        if len(texts) != 1:
            raise ValueError("Require one JSON text result or structuredContent")
        doc = json.loads(texts[0])
    if not isinstance(doc, dict):
        raise ValueError("Expected NSE quote-equity object")
    return doc


def positive(value):
    if value is None:
        return None
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value <= 0
    ):
        raise ValueError("Invalid exchange metadata number")
    return value


def context(doc, symbol, observed_at):
    """observed_at is caller receipt time, not a verified exchange price timestamp."""
    if (
        isinstance(observed_at, bool)
        or not isinstance(observed_at, (int, float))
        or not math.isfinite(observed_at)
        or observed_at <= 0
    ):
        raise ValueError("Explicit receipt time required")
    raw = unwrap(doc)
    actual = raw.get("info", {}).get("symbol") or raw.get("metadata", {}).get("symbol") or raw.get("symbol")
    if not actual or actual != symbol:
        raise ValueError("NSE symbol mismatch")
    security, prices, meta = raw.get("securityInfo", {}), raw.get("priceInfo", {}), raw.get("metadata", {})
    series = meta.get("series") or raw.get("series")
    tick = positive(security.get("tickSize", raw.get("tickSize")))
    lower = positive(prices.get("lowerCP"))
    upper = positive(prices.get("upperCP"))
    if lower is not None and upper is not None and lower >= upper:
        raise ValueError("Invalid exchange circuit bounds")
    return dict(
        schema="kubera.nse-context.v1",
        symbol=symbol,
        source="nse_mcp_export",
        observed_at=observed_at,
        series=series,
        tick_size=tick,
        lower_circuit=lower,
        upper_circuit=upper,
        provider_timestamp=meta.get("lastUpdateTime") or prices.get("lastUpdateTime"),
        execution_grade=False,
        warnings=[
            "Receipt time does not establish exchange-data freshness.",
            "Public MCP data is context only; verify tick/circuits and instrument identity with the broker.",
            "This does not establish MIS permission or current exchange trading status.",
        ],
    )


def attach(review, doc, now):
    if doc.get("schema") != "kubera.nse-context.v1" or doc.get("symbol") != review.get("symbol"):
        raise ValueError("Exchange context identity mismatch")
    if doc.get("execution_grade") is not False or doc.get("source") != "nse_mcp_export":
        raise ValueError("NSE context cannot be promoted to execution-grade data")
    positive(doc.get("tick_size"))
    lower, upper = positive(doc.get("lower_circuit")), positive(doc.get("upper_circuit"))
    if lower is not None and upper is not None and lower >= upper:
        raise ValueError("Invalid exchange circuit bounds")
    stamp = doc.get("observed_at")
    if isinstance(stamp, bool) or not isinstance(stamp, (float, int)) or not math.isfinite(stamp):
        raise ValueError("Invalid exchange context receipt time")
    review["exchange_context"] = doc
    review["warnings"].extend(doc.get("warnings", []))
    if not 0 <= now - stamp <= 300:
        review["reasons"].append("STALE_EXCHANGE_CONTEXT")
    if doc.get("series") != "EQ":
        review["reasons"].append("EXCHANGE_SERIES_NOT_CONFIRMED_EQ")
    if review["reasons"]:
        review["status"] = "BLOCKED"
    return review
