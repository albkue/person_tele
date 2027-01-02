# News digest bot

Private Telegram bot: tech news and Cambodia tech jobs, twice a day, data roles first.
Rule-based only (keywords, scores, SQL counts). No LLM. Runs free on GitHub Actions.

## Architecture

```mermaid
flowchart LR
    cron[cron-job.org<br/>07:00 / 17:30 / Sun 08:00] -->|workflow_dispatch| gha
    tg[Telegram] -->|button, /command| worker[Cloudflare Worker<br/>+ KV inbox]
    worker -->|/command: workflow_dispatch| gha[GitHub Actions<br/>python -m src.main]
    gha -->|collect clicks| worker
    gha --> collectors[collectors/] --> db[(SQLite<br/>state branch)]
    db --> processors[processors/<br/>dedupe, filter, score] --> notifiers[notifiers/] --> tg
```

A run is stateless apart from the database. Items are marked delivered only after Telegram accepts
them, so a repeated trigger sends nothing twice.

## Environment variables

| Name | Needed | Meaning |
|---|---|---|
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | yes | bot and private channel |
| `DB_PATH` | no | SQLite file, default `data/news_digest.db` |
| `SOURCES_PATH`, `JOBS_PATH` | no | config files, default `config/*.yaml` |
| `WORKER_URL`, `WORKER_SECRET` | for buttons | where the run collects clicks |

## Run by hand (PowerShell)

```powershell
pip install -e ".[dev]"
pytest
node --test worker/worker.test.mjs
python -m src.main --dry-run                               # print the digest, send nothing
python -m src.main --slot morning                          # real digest
python -m src.main --job weekly                            # weekly stats
python -m src.main --job command --command "/jobs"         # any chat command
```

A dry run still saves fetched items to the database. Point `DB_PATH` at a temporary file to avoid that.

## Configuration

- `config/sources.yaml`: sources, news categories, keywords, limits, send times.
- `config/jobs.yaml`: job tiers, Khmer and English keywords, exclusions, weights, threshold.
- `/addkeyword` and `/removekeyword` edits are stored in the database and applied on top.
- Changing a time means editing cron-job.org too; `send_times` only decides morning or evening.

## Setup

1. State branch, once:
   `git checkout --orphan state; git rm -rf .; git commit --allow-empty -m init; git push origin state; git checkout main`
2. Repository secrets: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `WORKER_URL`, `WORKER_SECRET`.
   Make the repository **private**: the database on `state` records which jobs you saved and applied to.
3. cron-job.org: POST `https://api.github.com/repos/OWNER/REPO/actions/workflows/digest.yml/dispatches`
   with body `{"ref":"main"}` at 07:00 and 17:30, and `{"ref":"main","inputs":{"job":"weekly"}}`
   on Sunday 08:00 (timezone Asia/Phnom_Penh).

### Buttons and commands (Cloudflare Worker, free plan)

```powershell
cd worker
npx wrangler login
npx wrangler kv namespace create INBOX        # put the id into wrangler.toml, set GITHUB_REPO too
npx wrangler deploy
npx wrangler secret put TELEGRAM_BOT_TOKEN
npx wrangler secret put TELEGRAM_CHAT_ID
npx wrangler secret put GITHUB_TOKEN          # fine-grained token, this repo only, Actions: read and write
npx wrangler secret put WEBHOOK_SECRET        # any long random string
npx wrangler secret put WORKER_SECRET         # another one; also a repository secret
```

Then register the webhook once (the bot must be an admin of the channel):

```powershell
Invoke-RestMethod "https://api.telegram.org/bot$env:TELEGRAM_BOT_TOKEN/setWebhook" -Method Post -ContentType application/json -Body (@{
  url = "https://news-digest-webhook.<you>.workers.dev/"; secret_token = "<WEBHOOK_SECRET>"
  allowed_updates = @("message", "channel_post", "callback_query") } | ConvertTo-Json)
```

## Collectors

One file per source type in `src/collectors/`. To add a source with an existing type, add it to
`sources.yaml`. A new type is one new file: subclass `Collector`, set `type`, return items.

| File | Reads | If it breaks |
|---|---|---|
| `camhr.py` | `api.camhr.com/v1.0.0/jobs/simple/page-query` and `/jobs/{id}` (undocumented) | DevTools > Network on camhr.com/a/job, copy the new URLs |
| `bongthom.py` | `/rss.xml`; detail `time[datetime]` and `.break-word.panel` | check `<item>` in the feed, re-inspect the two selectors |
| `hrkhmer.py` | `/wp-json/wp/v2/jobs?_embed=wp:term` | `/wp-json/wp/v2/types` shows the post type |
| `jobify.py` | `api-v1.jobify.works/api/v1/jobposts` and `/jobposts/{id}` | DevTools > Network on jobify.works/jobs, copy the new URLs |
| `telegram_web.py` | `t.me/s/<channel>`: `.tgme_widget_message_text`, `.tgme_widget_message_date time` | re-inspect those classes |
| `html_links.py` | Smart Axiata, KhmerOnlineJobs: `link_selector` in YAML | change the selector |
| `rss.py` | any RSS or Atom feed | check the feed URL |
| `hn.py` | official Firebase API, `beststories` with 100+ points | github.com/HackerNews/API |
| `devto.py` | `dev.to/api/articles?top=1` | developers.forem.com/api |

A job source that returns nothing 3 runs in a row raises a Telegram alert.

Not collected: **Khmer24** answers automated requests with HTTP 403, and the bot does not work around that.

## Later

Postgres (implement `storage/base.py`), Kafka, embeddings, LLM summaries.
