import argparse
import logging
import sys
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx

from src.config import load_config
from src.notifiers import telegram
from src.notifiers.formatter import build_messages
from src.collectors import camhr, html_links, json_api, rss, telegram_web
from src.collectors.base import with_retry
from src.processors.ranker import select
from src.storage import Storage

log = logging.getLogger("digest")
FETCHERS = {"camhr": camhr.fetch, "rss": rss.fetch, "json_api": json_api.fetch,
            "telegram_channel": telegram_web.fetch, "html_links": html_links.fetch}
ALERT_AFTER = 3


def run(slot: str | None, dry_run: bool) -> None:
    start = time.monotonic()
    cfg = load_config()
    tz = ZoneInfo(cfg["digest"]["timezone"])
    now = datetime.now(tz)
    slot = slot or ("morning" if now.hour < 12 else "evening")
    env = cfg["env"]
    db = Storage(env["db_path"])

    ok = failed = fetched = 0
    sources = [s for s in cfg["sources"] if s.get("enabled", True)]
    with httpx.Client(timeout=15, follow_redirects=True,
                      headers={"User-Agent": "news-digest-bot/0.1"}) as client:
        for s in sources:
            try:
                items = with_retry(lambda: FETCHERS[s["type"]](s, client))
                fetched += db.insert_items(items)
                db.record_health(s["name"], None)
                ok += 1
            except Exception as e:  # one bad source must never stop the run
                failed += 1
                streak = db.record_health(s["name"], repr(e))
                level = logging.ERROR if streak >= ALERT_AFTER else logging.WARNING
                log.log(level, "source %s failed (%d in a row): %r", s["name"], streak, e)

        weights = {s["name"]: s.get("weight", 1.0) for s in sources}
        # drop backlog from sources since removed/disabled
        backlog = [r for r in db.undelivered() if r["source_name"] in weights]
        source_age = {s["name"]: s["max_age_hours"] for s in sources if "max_age_hours" in s}
        max_age = cfg["digest"]["max_age_hours"]
        selected = select(backlog, cfg["categories"], weights, cfg["digest"]["max_total_items"],
                          max_age_hours=max_age, source_age=source_age,
                          more_per_category=cfg["digest"]["more_per_category"])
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
