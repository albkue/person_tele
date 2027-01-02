from datetime import datetime, timezone

from src.processors.keywords import first_match, found

RECENCY_WINDOW_H = 48.0


def classify(row: dict, text: str, categories: dict) -> str | None:
    """Trusted sources keep their category; the rest go to the first keyword match."""
    if row["category"] in categories:
        return row["category"]
    return next((c for c, rule in categories.items()
                 if first_match(text, rule.get("include_keywords", []))), None)


def _recency(published_at: str | None, now: datetime) -> float:
    if not published_at:
        return 0.0
    age_h = (now - datetime.fromisoformat(published_at)).total_seconds() / 3600
    return max(0.0, 1.0 - max(age_h, 0.0) / RECENCY_WINDOW_H)


def select(rows: list[dict], categories: dict, weights: dict, max_total: int,
           now: datetime | None = None, max_age_hours: float | None = None,
           source_age: dict | None = None, more_per_category: int = 0,
           exclude: list[str] | None = None, per_source: int | None = None) -> list[dict]:
    """Drop stale and excluded items, categorise, score, then cap per source, category and overall.

    Items older than max_age_hours (per-source override in source_age) are dropped;
    age uses published_at, else first-seen fetched_at.

    Score = (recency + keyword_hits) * source_weight. At most max_total items are "shown"
    (round-robin across categories, capped by each category's max_items); up to
    more_per_category further items per category come back with more=True.
    Result is grouped by category in config order, shown first, best first within each.
    """
    now = now or datetime.now(timezone.utc)
    scored = []
    for r in rows:
        ts = r.get("published_at") or r.get("fetched_at")
        if max_age_hours is not None and ts:
            limit = (source_age or {}).get(r["source_name"], max_age_hours)
            if (now - datetime.fromisoformat(ts)).total_seconds() / 3600 > limit:
                continue
        text = f"{r['title']} {r.get('summary') or ''}"
        if first_match(text, exclude or []):
            continue
        cat = classify(r, text, categories)
        if cat is None:
            continue
        hits = sum(found(text, k) for k in categories[cat].get("include_keywords", []))
        score = (_recency(ts, now) + hits) * weights.get(r["source_name"], 1.0)
        scored.append({**r, "category": cat, "score": score})

    by_cat: dict[str, list[dict]] = {c: [] for c in categories}
    used: dict[str, int] = {}
    for r in sorted(scored, key=lambda x: x["score"], reverse=True):
        used[r["source_name"]] = used.get(r["source_name"], 0) + 1
        if per_source is None or used[r["source_name"]] <= per_source:
            by_cat[r["category"]].append(r)

    # Round-robin so every category gets visible slots (scores are not comparable across categories).
    shown: dict[str, list[dict]] = {c: [] for c in categories}
    total, progressed = 0, True
    while total < max_total and progressed:
        progressed = False
        for cat, items in by_cat.items():
            n = len(shown[cat])
            if total < max_total and n < categories[cat].get("max_items", max_total) and n < len(items):
                shown[cat].append(items[n])
                total += 1
                progressed = True

    out: list[dict] = []
    for cat, items in by_cat.items():
        out += [{**x, "more": False} for x in shown[cat]]
        out += [{**x, "more": True} for x in items[len(shown[cat]):][:more_per_category]]
    return out
