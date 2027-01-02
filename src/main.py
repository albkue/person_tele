import argparse
import html
import logging
import sys
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import httpx

from src.config import load_config
from src.notifiers import telegram
from src.notifiers.formatter import build_messages
from src.collectors import COLLECTORS
from src.collectors.base import JOBS_CATEGORY, USER_AGENT, Fetcher, Job
from src.processors.dedupe import dedupe_jobs
from src.processors.filter import select_jobs, title_relevant
from src.processors.ranker import select
from src.storage import SqliteStorage
from src.storage.base import Storage

log = logging.getLogger("digest")
ZERO_ALERT_AT = 3
DETAIL_LIMIT = 30  # job detail pages per source per run


def collect(sources: list[dict], fetcher: Fetcher, db: Storage, wants_detail) -> tuple[int, int, int, list[str]]:
    """Run every collector; one bad source never stops the rest. Returns ok, failed, new, alerts."""
    ok = failed = new = 0
    alerts = []
    for s in sources:
        found = 0
        try:
            collector = COLLECTORS[s["type"]](s, fetcher)
            items = collector.collect()
            found = len(items)
            fresh = [i for i in items if isinstance(i, Job)
                     and not db.has(i.url_hash) and wants_detail(i.title)]
            for job in fresh[:DETAIL_LIMIT]:
                try:
                    collector.enrich(job)
                except Exception as e:  # keep the job, just without details
                    log.warning("source %s: no details for %s: %r", s["name"], job.url, e)
            new += db.insert_items(items)
            db.record_health(s["name"], None)
            ok += 1
        except Exception as e:
            failed += 1
            streak = db.record_health(s["name"], repr(e))
            log.warning("source %s failed (%d in a row): %r", s["name"], streak, e)
        log.info("source=%s fetched=%d", s["name"], found)
        if s["category"] == JOBS_CATEGORY and db.record_count(s["name"], found) == ZERO_ALERT_AT:
            alerts.append(f"⚠️ {s['name']} returned 0 jobs {ZERO_ALERT_AT} runs in a row")
    return ok, failed, new, alerts


def run(slot: str | None, dry_run: bool) -> None:
    start = time.monotonic()
    cfg = load_config()
    tz = ZoneInfo(cfg["digest"]["timezone"])
    now = datetime.now(tz)
    slot = slot or ("morning" if now.hour < 12 else "evening")
    env = cfg["env"]
    db = SqliteStorage(env["db_path"])

    sources = [s for s in cfg["sources"] if s.get("enabled", True)]
    with httpx.Client(timeout=40, follow_redirects=True, headers={"User-Agent": USER_AGENT}) as client:
        ok, failed, fetched, alerts = collect(
            sources, Fetcher(client), db, lambda title: title_relevant(title, cfg["jobs"]))
        for alert in alerts:
            if dry_run:
                print(alert)
            else:
                telegram.send_message(client, env["token"], env["chat_id"], html.escape(alert))

        weights = {s["name"]: s.get("weight", 1.0) for s in sources}
        # drop backlog from sources since removed/disabled
        backlog = [r for r in db.undelivered() if r["source_name"] in weights]
        source_age = {s["name"]: s["max_age_hours"] for s in sources if "max_age_hours" in s}
        max_age = cfg["digest"]["max_age_hours"]
        news = [r for r in backlog if r["category"] != JOBS_CATEGORY]
        selected = select(news, cfg["categories"], weights, cfg["digest"]["max_total_items"],
                          max_age_hours=max_age, source_age=source_age,
                          more_per_category=cfg["digest"]["more_per_category"],
                          exclude=cfg["digest"]["exclude_keywords"], per_source=cfg["digest"]["per_source"])
        jobs = dedupe_jobs([r for r in backlog if r["category"] == JOBS_CATEGORY], db.delivered_jobs())
        selected += select_jobs(jobs, cfg["jobs"],
                                datetime.now(timezone.utc), now.date(), max_age, source_age)
        # category whose priority_slot matches this slot goes first (jobs in the morning)
        order = sorted(cfg["categories"], key=lambda c: cfg["categories"][c].get("priority_slot") != slot)
        header = f"<b>{slot.title()} digest</b> · {now:%a %d %b %H:%M} · {sum(not r['more'] for r in selected)} top + {sum(r['more'] for r in selected)} more"
        messages = build_messages(selected, cfg["categories"], header, tz, order,
                                  cfg["digest"]["summary_items"], now) if selected else []

        sent = 0
        for text, ids in messages:
            if dry_run:
                print(text, "\n" + "-" * 40)
            else:
                telegram.send_message(client, env["token"], env["chat_id"], text)
            # mark only after Telegram confirmed; dry-run leaves items undelivered
            if not dry_run:
                db.mark_delivered(ids)
            sent += len(ids)

    db.purge(cfg["digest"]["retention_days"])
    ms = int((time.monotonic() - start) * 1000)
    db.log_run(slot, ok, failed, fetched, sent, ms)
    log.info("run done slot=%s ok=%d failed=%d new=%d sent=%d %dms", slot, ok, failed, fetched, sent, ms)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # Windows console is cp1252
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    ap = argparse.ArgumentParser()
    ap.add_argument("--slot", choices=["morning", "evening"])
    ap.add_argument("--dry-run", action="store_true", help="print digest, do not send or mark delivered")
    a = ap.parse_args()
    run(a.slot, a.dry_run)
