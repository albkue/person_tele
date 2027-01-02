import argparse
import html
import logging
import sys
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx

from src.config import load_config
from src.notifiers import telegram
from src.notifiers.formatter import build_jobs, build_news
from src.collectors import COLLECTORS
from src.commands import HELP, apply_keyword_edits, handle_clicks, keyword_command, parse_command
from src.collectors.base import JOBS_CATEGORY, USER_AGENT, Fetcher, Job
from src.processors.dedupe import dedupe_jobs
from src.processors.filter import select_jobs, title_relevant
from src.processors.ranker import select
from src.processors.score import is_junior, skills_in, tier_of
from src.stats import stats_message
from src.storage import SqliteStorage
from src.storage.base import Storage

log = logging.getLogger("digest")
ZERO_ALERT_AT = 3
DETAIL_LIMIT = 30  # job detail pages per source per run


def tag_job(job: Job, cfg: dict) -> None:
    """Facts the weekly stats count in SQL."""
    tier = tier_of(job.title, cfg) if title_relevant(job.title, cfg) else None
    job.tier = tier["name"] if tier else None
    job.junior = int(is_junior(job.title, job.raw_text, cfg))
    job.skills = ",".join(skills_in(f"{job.title} {job.raw_text}", cfg))


def collect(sources: list[dict], fetcher: Fetcher, db: Storage, jobs_cfg: dict) -> tuple[int, int, int, int, list[str]]:
    """Run every collector; one bad source never stops the rest.

    Returns ok, failed, fetched, new, alerts.
    """
    ok = failed = fetched = new = 0
    alerts = []
    for s in sources:
        found = 0
        try:
            collector = COLLECTORS[s["type"]](s, fetcher)
            items = collector.collect()
            found = len(items)
            fetched += found
            fresh = [i for i in items if isinstance(i, Job)
                     and not db.has(i.url_hash) and title_relevant(i.title, jobs_cfg)]
            for job in fresh[:DETAIL_LIMIT]:
                try:
                    collector.enrich(job)
                except Exception as e:  # keep the job, just without details
                    log.warning("source %s: no details for %s: %r", s["name"], job.url, e)
            for item in items:
                if isinstance(item, Job):
                    tag_job(item, jobs_cfg)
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
    return ok, failed, fetched, new, alerts


class Bot:
    def __init__(self, dry_run: bool = False):
        self.dry_run = dry_run
        self.cfg = load_config()
        self.env = self.cfg["env"]
        self.tz = ZoneInfo(self.cfg["digest"]["timezone"])
        self.now = datetime.now(self.tz)
        self.db = SqliteStorage(self.env["db_path"])

    def send(self, client: httpx.Client, text: str, ids: list[int] = (), keyboard: dict | None = None) -> None:
        if self.dry_run:
            print(text, "\n" + "-" * 40)
            return
        telegram.send_message(client, self.env["token"], self.env["chat_id"], text, keyboard)
        self.db.mark_delivered(list(ids))  # only after Telegram confirmed

    def jobs_cfg(self) -> dict:
        return apply_keyword_edits(self.cfg["jobs"], self.db.keyword_edits())

    def with_tags(self, rows: list[dict]) -> list[dict]:
        tags = {s["name"]: s.get("tag") for s in self.cfg["sources"]}
        return [r | {"tag": tags.get(r["source_name"])} for r in rows]

    def digest(self, client: httpx.Client, slot: str | None = None) -> None:
        start = time.monotonic()
        cfg, digest, db = self.cfg, self.cfg["digest"], self.db
        evening = digest["send_times"]["evening"]
        slot = slot or ("morning" if f"{self.now:%H:%M}" < evening else "evening")
        jobs_cfg = self.jobs_cfg()
        sources = [s for s in cfg["sources"] if s.get("enabled", True)]
        ok, failed, fetched, new, alerts = collect(sources, Fetcher(client), db, jobs_cfg)
        for alert in alerts:
            self.send(client, html.escape(alert))

        weights = {s["name"]: s.get("weight", 1.0) for s in sources}
        # drop backlog from sources since removed/disabled
        backlog = [r for r in db.undelivered() if r["source_name"] in weights]
        source_age = {s["name"]: s["max_age_hours"] for s in sources if "max_age_hours" in s}
        max_age = digest["max_age_hours"]
        news_rows = [r for r in backlog if r["category"] != JOBS_CATEGORY]
        job_rows = [r for r in backlog if r["category"] == JOBS_CATEGORY]
        news = select(news_rows, cfg["categories"], weights,
                      digest["max_total_items"], max_age_hours=max_age, source_age=source_age,
                      more_per_category=digest["more_per_category"],
                      exclude=digest["exclude_keywords"], per_source=digest["per_source"])
        rows = dedupe_jobs(job_rows, db.delivered_jobs())
        jobs = select_jobs(rows, jobs_cfg, datetime.now(timezone.utc), self.now.date(), max_age, source_age)

        header = f"<b>{slot.title()} digest</b> · {self.now:%a %d %b}"
        blocks = [("news", self.with_tags(news)), ("jobs", self.with_tags(jobs))]
        if cfg["categories"].get(JOBS_CATEGORY, {}).get("priority_slot") == slot:
            blocks.reverse()  # jobs first
        messages = []
        for kind, block in blocks:
            title = header if not messages else ""
            messages += build_news(block, cfg["categories"], title) if kind == "news" else build_jobs(block, title)

        sent = 0
        for text, ids, keyboard in messages:
            self.send(client, text, ids, keyboard)
            sent += len(ids)
        db.purge(digest["retention_days"])
        ms = int((time.monotonic() - start) * 1000)
        db.log_run(slot, ok, failed, fetched, sent, ms)
        log.info("run done slot=%s sources_ok=%d sources_failed=%d fetched=%d new=%d deduped=%d filtered=%d"
                 " sent=%d %dms", slot, ok, failed, fetched, new, len(job_rows) - len(rows),
                 len(news_rows) - len(news) + len(rows) - len(jobs), sent, ms)

    def open_jobs(self, client: httpx.Client) -> None:
        since = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat(timespec="seconds")
        rows = dedupe_jobs(self.db.recent_jobs(JOBS_CATEGORY, since), [])
        jobs = select_jobs(rows, self.jobs_cfg(), datetime.now(timezone.utc), self.now.date(), float("inf"))
        messages = build_jobs(self.with_tags(jobs), "<b>Open jobs, last 7 days</b>")
        for text, ids, keyboard in messages:
            self.send(client, text, ids, keyboard)
        if not messages:
            self.send(client, "No open jobs above the threshold in the last 7 days.")

    def weekly(self, client: httpx.Client) -> None:
        week = "{}-W{}".format(*self.now.isocalendar()[:2])
        if not self.cfg["digest"]["weekly_stats"] or self.db.get_setting("weekly_sent") == week:
            return  # a second trigger in the same week sends nothing
        self.send(client, stats_message(self.db, JOBS_CATEGORY))
        if not self.dry_run:
            self.db.set_setting("weekly_sent", week)

    def command(self, client: httpx.Client, text: str) -> None:
        name, args = parse_command(text)
        if name == "digest":
            self.digest(client)
        elif name == "jobs":
            self.open_jobs(client)
        elif name == "stats":
            self.send(client, stats_message(self.db, JOBS_CATEGORY))
        elif name in ("pause", "resume"):
            self.db.set_setting("paused", "1" if name == "pause" else "0")
            self.send(client, "Scheduled digests paused. /resume to restart." if name == "pause"
                      else "Scheduled digests on.")
        elif name in ("addkeyword", "removekeyword"):
            self.send(client, keyword_command(self.db, name, args))
        else:
            self.send(client, HELP)


def run(job: str = "digest", slot: str | None = None, command: str = "", dry_run: bool = False) -> None:
    bot = Bot(dry_run)
    with httpx.Client(timeout=40, follow_redirects=True, headers={"User-Agent": USER_AGENT}) as client:
        if not dry_run:
            handle_clicks(bot.db, client, bot.env)
        if job == "command":
            bot.command(client, command)
        elif job == "weekly":
            bot.weekly(client)
        elif bot.db.get_setting("paused") == "1":
            log.info("digests are paused, nothing sent")
        else:
            bot.digest(client, slot)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # Windows console is cp1252
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # its lines would print the bot token
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", choices=["digest", "weekly", "command"], default="digest")
    ap.add_argument("--slot", choices=["morning", "evening"])
    ap.add_argument("--command", default="", help='with --job command, e.g. "/jobs"')
    ap.add_argument("--dry-run", action="store_true", help="print, do not send or mark delivered")
    a = ap.parse_args()
    run(a.job, a.slot, a.command, a.dry_run)
