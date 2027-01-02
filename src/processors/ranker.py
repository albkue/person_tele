import re
from datetime import datetime, timezone

RECENCY_WINDOW_H = 48.0


def _hits(text: str, keywords: list[str]) -> int:
    # word-boundary match so "go" does not hit "google"
    return sum(1 for k in keywords if re.search(rf"\b{re.escape(k.lower())}\b", text))


def matches(title: str, rule: dict) -> bool:
    """Does a job title look relevant enough to be worth fetching its detail page?"""
    text = title.lower()
    return bool(_hits(text, rule.get("include_keywords", []))) and not _hits(text, rule.get("exclude_keywords", []))


def _recency(published_at: str | None, now: datetime) -> float:
    if not published_at:
        return 0.0
    age_h = (now - datetime.fromisoformat(published_at)).total_seconds() / 3600
    return max(0.0, 1.0 - max(age_h, 0.0) / RECENCY_WINDOW_H)


def select(rows: list[dict], categories: dict, weights: dict, max_total: int,
           now: datetime | None = None, max_age_hours: float | None = None,
           source_age: dict | None = None, more_per_category: int = 0) -> list[dict]:
    """Filter by keyword rules (include = any required, exclude = none allowed, boost = score only), score, cap per category then overall.

    Items older than max_age_hours (per-source override in source_age) are dropped;
    age uses published_at, else first-seen fetched_at.

    Score = (recency + keyword_hits) * source_weight. At most max_total items are "shown"
    (round-robin across categories, capped by each category's max_items); up to
    more_per_category further items per category come back with more=True.
    Result is grouped by category in config order, shown first, best first within each.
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

    for items in by_cat.values():
        items.sort(key=lambda x: x["score"], reverse=True)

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
