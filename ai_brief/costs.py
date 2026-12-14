"""Standard short-context USD estimates. Source and assumptions are shown in the report."""

# Input, cached input, 30-minute cache write, output per million tokens (2026-12-14).
PRICES = {"gpt-6.2-astra": (8, .40, 10, 40), "gpt-6.3-astra": (8, .40, 10, 40),
          "gpt-6.2-sol": (2, .10, 2.50, 10)}


def estimate(models):
    if not models:
        return None
    total = 0
    for model, row in models.items():
        if model not in PRICES or row.get("responses_without_usage") or not {"input_tokens", "output_tokens"} <= row.keys():
            return None
        regular, cached, write, output = PRICES[model]
        details = row.get("token_details", {})
        hits = details.get("cached_input", {}).get("tokens", 0)
        writes = details.get("cache_write_input", {}).get("tokens", 0)
        normal = row["input_tokens"] - hits - writes
        if normal < 0:
            return None
        total += (normal * regular + hits * cached + writes * write + row["output_tokens"] * output) / 1_000_000
        total += row.get("searches", 0) * .01
    return total


def track_request(state, digest):
    if isinstance(digest, str):
        state.setdefault("request_keys", []).append(digest)


def request_stats(state):
    keys = state.get("request_keys", [])
    return {"measured": len(keys), "duplicates": len(keys) - len(set(keys))}


def developer_health(edition):
    usage = edition["usage"]
    sources = list(edition["sources"].values())
    return {"cost": estimate({usage.get("model"): usage}),
            "collected": sources.count("已采集"), "total": len(sources),
            "reused": sum(bool(c.get("reused")) for c in edition["cards"])}
