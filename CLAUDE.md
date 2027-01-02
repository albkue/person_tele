# News Digest Bot

Personal one-shot batch pipeline: fetch RSS/JSON sources, dedupe, rank, send a digest to a private
Telegram channel at 07:00 and 17:30 Asia/Phnom_Penh. Owner: Sothy Eng. No web server.

Source of truth for scope: `news_digest_requirements.md` and `tech_stack_and_architecture.md`
(in `C:\Users\HP Omen 16\Downloads`). Follow them; v1 = Must items only.

## Commands (PowerShell)

- Install: `pip install -e ".[dev]"`
- Test: `pytest` and `node --test worker/worker.test.mjs`
- Dry run: `python -m src.main --dry-run` (use a temporary `DB_PATH`, fetched items are saved)
- Jobs: `--job digest|weekly|command --command "/jobs"`. Setup and env vars: `README.md`

## Layout

- `src/main.py` `Bot` (digest, jobs, weekly, commands). One failing source never aborts a run.
- `src/collectors/` one file per source type, auto-registered; `base.py` has `Item`, `Job`, `Fetcher`.
- `src/processors/` URL normalise, news ranker, job filter/score, cross-source dedupe, keyword matching.
- `src/notifiers/` one line per item, job buttons, Bot API. `src/storage/` interface + SQLite.
- `worker/` Cloudflare Worker for buttons and commands.
- `config/sources.yaml` sources and news categories; `config/jobs.yaml` job keywords and weights.

## Rules

- Delivery is driven by `delivered_at IS NULL`. Mark delivered only after Telegram returns 200.
- Timestamps stored as UTC ISO-8601. Slot logic uses the configured timezone (Asia/Phnom_Penh).
- Secrets only via env. Never commit `.env` or `*.db` (except on the `state` branch).
- Telegram parse_mode is HTML: every dynamic string goes through `html.escape`.
- Khmer keywords match as substrings; English as whole words.
- No LLM or AI summaries. Do not work around a site's bot blocking.
- New logic in dedupe, filtering, scoring or formatting needs a test in `tests/`.
- Scheduling is external (cron-job.org). No Dockerfile or crontab.
