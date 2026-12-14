from src.ingestion.html_links import parse_links
from src.ingestion.telegram_web import parse_channel

SRC = {"name": "s", "category": "C2_JOBS", "url": "https://x.com/careers",
       "link_selector": "a[href^='/careers/']", "title_cut": r"\s*[✨🔥]"}


def test_html_links_cuts_title_dedupes_and_absolutizes():
    html = ('<a href="/careers/1/dev">Backend Dev ✨ New Dept</a><a href="/careers/1/dev">dup</a>'
            '<a href="/other">no</a>')
    (it,) = parse_links(SRC, html)
    assert it.title == "Backend Dev" and it.canonical_url == "https://x.com/careers/1/dev"


def test_telegram_channel_parse():
    html = ('<div class="tgme_widget_message"><div class="tgme_widget_message_text">Hiring Python intern</div>'
            '<a class="tgme_widget_message_date" href="https://t.me/c/5"><time datetime="2026-01-01T07:00:00+07:00"></time></a></div>'
            '<div class="tgme_widget_message"><a class="tgme_widget_message_date" href="https://t.me/c/6"></a></div>')
    (it,) = parse_channel(SRC, html)
    assert it.title == "Hiring Python intern" and it.published_at == "2026-01-01T00:00:00+00:00"
