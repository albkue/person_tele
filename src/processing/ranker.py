import re
from datetime import datetime, timezone

RECENCY_WINDOW_H = 48.0


def _hits(text: str, keywords: list[str]) -> int:
    # word-boundary match so "go" does not hit "google"
    return sum(1 for k in keywords if re.search(rf"\b{re.escape(k.lower())}\b", text))


def _recency(published_at: str | None, now: datetime) -> float:
    if not published_at:
        return 0.0
    age_h = (now - datetime.fromisoformat(published_at)).total_seconds() / 3600
    return max(0.0, 1.0 - max(age_h, 0.0) / RECENCY_WINDOW_H)


def select(rows: list[dict], categories: dict, weights: dict, max_total: int,
           now: datetime | None = None, max_age_hours: float | None = None,
           source_age: dict | None = None) -> list[dict]:
    """Filter by keyword rules (include = any required, exclude = none allowed, boost = score only), score, cap per category then overall.

    Items older than max_age_hours (per-source override in source_age) are dropped;
    age uses published_at, else first-seen fetched_at.

    Score = (recency + keyword_hits) * source_weight. Result is grouped by
    category in config order, best first within each.
    """
    now = now or datetime.now(timezone.utc)
    by_cat: dict[str, list[dict]] = {c: [] for c in categories}
    for r in rows:
        rule = categories.get(r["category"])
        if rule is None:
            continue
        ts = r.get("published_at") or r.get("fetched_at")
        if max_age_hours is not None and ts:
            limit = (source_age or {}).get(r["source_name"], max_age_hours)
            if (now - datetime.fromisoformat(ts)).total_seconds() / 3600 > limit:
                continue
        text = f"{r['title']} {r.get('summary') or ''}".lower()
        if _hits(text, rule.get("exclude_keywords", [])):
            continue
        include = rule.get("include_keywords", [])
        hits = _hits(text, include)
        if include and not hits:
            continue
        hits += _hits(text, rule.get("boost_keywords", []))  # score only, never required
        score = (_recency(ts, now) + hits) * weights.get(r["source_name"], 1.0)
        by_cat[r["category"]].append({**r, "score": score})

    picked: list[dict] = []
    for cat, items in by_cat.items():
        items.sort(key=lambda x: x["score"], reverse=True)
        picked += items[: categories[cat].get("max_items", max_total)]

    if len(picked) > max_total:
        keep = {id(x) for x in sorted(picked, key=lambda x: x["score"], reverse=True)[:max_total]}
        picked = [x for x in picked if id(x) in keep]
    order = {c: i for i, c in enumerate(categories)}
    return sorted(picked, key=lambda x: (order[x["category"]], -x["score"]))
