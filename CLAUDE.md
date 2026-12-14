# News Digest Bot

Personal one-shot batch pipeline: fetch RSS/JSON sources, dedupe, rank, send a digest to a private
Telegram channel at 07:00 and 17:30 Asia/Phnom_Penh. Owner: Sothy Eng. No web server.

Source of truth for scope: `news_digest_requirements.md` and `tech_stack_and_architecture.md`
(in `C:\Users\HP Omen 16\Downloads`). Follow them; v1 = Must items only.

## Commands (PowerShell)

- Install: `pip install -e ".[dev]"`
- Test: `pytest`
- Dry run (prints digest, sends nothing, marks nothing delivered): `python -m src.main --dry-run`
- Real run: `python -m src.main [--slot morning|evening]` (needs `.env`, copy from `.env.example`)

## Layout

- `src/main.py` orchestrator. Per-source try/except: one failing source never aborts the run.
- `src/ingestion/` fetchers (`rss`, `json_api`), `base.py` has `Item`, `make_item`, `with_retry`.
- `src/processing/` `normalize.py` (URL canonicalize, hash, UTC), `ranker.py` (filter, score, caps).
- `src/delivery/` `formatter.py` (one message per category, one line per item, collapsed "More" blockquote, HTML escape), `telegram.py` (Bot API).
- `src/storage.py` SQLite: `items`, `source_health`, `run_logs`.
- `config/sources.yaml` sources, keywords, weights, caps. Add a source here only, no code change.

## Rules

- Delivery is driven by `delivered_at IS NULL`, not time windows. Mark delivered only after Telegram returns 200.
- All timestamps stored as UTC ISO-8601. Schedule/slot logic uses `Asia/Phnom_Penh`.
- Secrets only via env (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`). Never commit `.env` or `*.db`.
- Telegram parse_mode is HTML: every dynamic string goes through `html.escape`.
- Keep it small: no abstractions beyond the fetcher registry in `main.py` until a v2 feature needs them.
- New logic in dedupe, ranking, or formatting needs a pytest in `tests/`.
- Internal (C4) items must never go to third-party services (future LLM step must skip them).

## Deploy (GitHub Actions)

Workflow `.github/workflows/digest.yml` keeps the DB on an orphan `state` branch. Create once:

```
git checkout --orphan state; git rm -rf .; git commit --allow-empty -m init; git push origin state; git checkout main
```

Then add repo secrets `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`. Cron is in UTC (00:00, 10:30).

## Digest rules

- Only items posted within `digest.max_age_hours` (14h) are sent; date-only sources override per source.
- 10 shown items (round-robin over categories) + up to `more_per_category` collapsed under "More". Jobs first in the morning slot (`priority_slot`).
- Link previews off (`link_preview_options.is_disabled`).

## Not built yet (v1 gaps / v2)

C4 internal source, health/alert Telegram messages, `/digest` command, LLM summaries,
feedback buttons, near-duplicate clustering.
