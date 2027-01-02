"""Weekly job-market numbers, from the database only."""
from collections import Counter
from datetime import datetime, timedelta, timezone
from html import escape


def stats_message(db, category: str, days: int = 7) -> str:
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
    s = db.stats(category, since)
    skills = Counter(x for row in s["skills"] for x in row.split(","))
    lines = [f"📈 <b>Last {days} days</b>",
             f"New junior/intern jobs: {s['junior']}",
             f"Data roles: {s['data']}",
             "Top skills: " + (", ".join(f"{escape(k)} ({n})" for k, n in skills.most_common(8)) or "none yet"),
             "Hiring for data: " + (", ".join(f"{escape(c)} ({n})" for c, n in s["companies"]) or "none yet"),
             f"Saved: {s['actions'].get('saved', 0)} · Applied: {s['actions'].get('applied', 0)}"]
    return "\n".join(lines)
