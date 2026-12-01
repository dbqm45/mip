"""Cost estimate for Claude API usage (USD).

List prices per million tokens from the Anthropic price list (first-party API, standard speed).
Cache writes are priced at 1.25x input (5-minute TTL, the TTL used by MIP); cache reads as listed.
Override or extend with MIP_LLM_PRICING='{"model-id": {"input": 4, "output": 20, "cache_read": 0.2,
"cache_write": 5}}'. The figure is an estimate: it ignores negotiated discounts, taxes and batch pricing.
"""

from __future__ import annotations

import json
import os
from typing import Any

PRICES_USD_PER_MTOK: dict[str, dict[str, float]] = {
    "claude-fable-5-2": {"input": 8.0, "output": 40.0, "cache_read": 0.20, "cache_write": 10.0},
    "claude-fable-5-1": {"input": 10.0, "output": 50.0, "cache_read": 1.00, "cache_write": 12.5},
    "claude-opus-5-5": {"input": 4.0, "output": 20.0, "cache_read": 0.20, "cache_write": 5.0},
    "claude-opus-5": {"input": 5.0, "output": 25.0, "cache_read": 0.50, "cache_write": 6.25},
    "claude-opus-4-8": {"input": 5.0, "output": 25.0, "cache_read": 0.50, "cache_write": 6.25},
    "claude-sonnet-5-5": {"input": 2.0, "output": 10.0, "cache_read": 0.10, "cache_write": 2.5},
    "claude-sonnet-5": {"input": 2.0, "output": 10.0, "cache_read": 0.20, "cache_write": 2.5},
    "demo-mock": {"input": 0.0, "output": 0.0, "cache_read": 0.0, "cache_write": 0.0},  # offline demo judge
    "claude-haiku-5-5": {"input": 0.10, "output": 0.50, "cache_read": 0.01, "cache_write": 0.125},
}

USAGE_KEYS = ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")


def _prices() -> dict[str, dict[str, float]]:
    table = dict(PRICES_USD_PER_MTOK)
    raw = os.getenv("MIP_LLM_PRICING")
    if raw:
        try:
            table.update(json.loads(raw))
        except (ValueError, TypeError):
            pass
    return table


def price_for(model: str | None) -> dict[str, float] | None:
    if not model:
        return None
    table = _prices()
    if model in table:
        return table[model]
    # tolerate provider prefixes / suffixes, e.g. "anthropic.claude-opus-5-5"
    for key in sorted(table, key=len, reverse=True):
        if key in model:
            return table[key]
    return None


def cost_usd(model: str | None, usage: dict[str, Any]) -> float | None:
    """Estimated cost of one response. None when the model has no known price."""
    p = price_for(model)
    if p is None:
        return None
    total = (
        (usage.get("input_tokens") or 0) * p["input"]
        + (usage.get("output_tokens") or 0) * p["output"]
        + (usage.get("cache_read_input_tokens") or 0) * p["cache_read"]
        + (usage.get("cache_creation_input_tokens") or 0) * p["cache_write"]
    ) / 1_000_000
    return round(total, 6)


def total_tokens(usage: dict[str, Any]) -> int:
    return sum(int(usage.get(k) or 0) for k in USAGE_KEYS)
