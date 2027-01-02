import json

import httpx
import pytest

from src.collectors.base import Job, make_item
from src.commands import apply_keyword_edits, handle_clicks
from src.config import load_config
from src.main import Bot, tag_job
from src.processors.filter import title_relevant
from src.stats import stats_message

JOB_SRC = {"name": "s", "category": "C2_JOBS"}


@pytest.fixture
def bot(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "t.db"))
    return Bot()


def telegram(sent):
    def handler(request):
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"ok": True})
    return httpx.Client(transport=httpx.MockTransport(handler))


def add_job(bot, title="Junior Data Analyst", **kw):
    job = make_item(JOB_SRC, title, f"https://x.com/{title}", None, None, company="ACME", **kw)
    tag_job(job, bot.cfg["jobs"])
    bot.db.insert_items([job])
    return bot.db.undelivered()[-1]["id"]


def test_pause_keywords_and_unknown_command(bot):
    sent = []
    client = telegram(sent)
    for cmd in ("/pause", "/addkeyword software <cobol>", "/nonsense"):
        bot.command(client, cmd)
    assert bot.db.get_setting("paused") == "1"
    assert "&lt;cobol&gt;" in sent[1]["text"] and "/addkeyword" in sent[2]["text"]
    assert title_relevant("<cobol> officer", bot.jobs_cfg())


def test_removekeyword_overrides_config():
    cfg = apply_keyword_edits(load_config()["jobs"], [("data", "Data Analyst", False)])
    assert not title_relevant("Data Analyst", cfg)


def test_jobs_command_sends_buttons_and_ignored_jobs_disappear(bot):
    sent = []
    item_id = add_job(bot)
    bot.command(telegram(sent), "/jobs")
    assert sent[0]["reply_markup"]["inline_keyboard"][0][0]["callback_data"] == f"s:{item_id}"
    bot.db.set_action(item_id, "ignored")
    bot.command(telegram(sent), "/jobs")
    assert "No open jobs" in sent[1]["text"]


def test_clicks_are_saved_then_acknowledged():
    calls, saved = [], []

    def handler(request):
        calls.append(request.method)
        assert request.headers["authorization"] == "Bearer k"
        return httpx.Response(200, json=[{"key": "u:1", "data": "a:5"}, {"key": "u:2", "data": "bad"}])

    class Db:
        def set_action(self, *args):
            saved.append(args)

    handle_clicks(Db(), httpx.Client(transport=httpx.MockTransport(handler)),
                  {"worker_url": "https://w", "worker_secret": "k"})
    assert saved == [(5, "applied")] and calls == ["GET", "DELETE"]


def test_weekly_stats_count_and_send_once_a_week(bot):
    sent = []
    item_id = add_job(bot, raw_text="SQL and Python")
    add_job(bot, "Data Entry Clerk")
    bot.db.set_action(item_id, "saved")
    text = stats_message(bot.db, "C2_JOBS")
    assert "intern jobs: 1" in text and "Data roles: 1" in text and "SQL (1)" in text
    assert "ACME (1)" in text and "Saved: 1" in text
    bot.weekly(telegram(sent))
    bot.weekly(telegram(sent))
    assert len(sent) == 1


def test_digest_is_idempotent(bot, monkeypatch):
    monkeypatch.setattr("src.main.collect", lambda *a: (0, 0, 0, 0, []))
    bot.cfg["sources"] = [{"name": "s", "category": "C2_JOBS"}]
    add_job(bot)
    sent = []
    bot.digest(telegram(sent))
    bot.digest(telegram(sent))
    assert len(sent) == 1


def test_broken_worker_reply_does_not_stop_the_run():
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, text="<html>")))
    handle_clicks(None, client, {"worker_url": "https://w", "worker_secret": "k"})
