"""Decide which jobs get sent, and log why the others do not."""
import logging
from datetime import date, datetime

from src.processors.keywords import first_match
from src.processors.score import score, tier_of, years_required

log = logging.getLogger("digest")


def title_relevant(title: str, cfg: dict) -> bool:
    return tier_of(title, cfg) is not None and not first_match(title, cfg["exclude"])


def _age_hours(row: dict, now: datetime) -> float:
    ts = row.get("published_at") or row.get("fetched_at")
    return (now - datetime.fromisoformat(ts)).total_seconds() / 3600 if ts else 0


def select_jobs(rows: list[dict], cfg: dict, now: datetime, today: date, max_age_hours: float,
                source_age: dict | None = None) -> list[dict]:
    """Data jobs first, then by score. Rows past max_shown come back with more=True."""
    kept, stale = [], 0
    for r in rows:
        if _age_hours(r, now) > (source_age or {}).get(r["source_name"], max_age_hours):
            stale += 1  # old backlog, not worth a log line each
            continue
        tier, reason = tier_of(r["title"], cfg), None
        if r.get("close_date") and r["close_date"] < today.isoformat():
            reason = f"closed {r['close_date']}"
        elif word := first_match(r["title"], cfg["exclude"]):
            reason = f"excluded word '{word}'"
        elif tier is None:
            reason = "no tier keyword in title"
        elif (years := years_required(r)) > cfg["max_experience_years"]:
            reason = f"asks {years} years of experience"
        else:
            points, why = score(r, tier, cfg)
            if points < cfg["threshold"]:
                reason = f"score {points} < {cfg['threshold']} ({'; '.join(why)})"
        if reason:
            log.info("filtered [%s] %s: %s", r["source_name"], r["title"], reason)
        else:
            kept.append({**r, "score": points, "tier": cfg["tiers"].index(tier), "emoji": tier["emoji"]})
    if stale:
        log.info("filtered %d jobs older than the freshness window", stale)
    kept.sort(key=lambda r: (r["tier"], -r["score"]))
    shown, limit = cfg["max_shown"], cfg["max_shown"] + cfg["max_more"]
    return [{**r, "more": i >= shown} for i, r in enumerate(kept[:limit])]
