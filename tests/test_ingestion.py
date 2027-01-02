from src.collectors.html_links import parse_links
from src.collectors.telegram_web import parse_channel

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


def test_camhr_parse():
    from src.collectors.camhr import parse_jobs
    payload = {"data": {"result": [
        {"id": "1", "title": "Python Developer\t", "pubdate": "2026-12-14T00:00:00.000+0700",
         "employer": {"company": "Acme"}, "cities": "Phnom Penh"},
        {"id": "2", "title": " "}]}}
    (it,) = parse_jobs(SRC, payload)
    assert it.title == "Python Developer" and it.canonical_url == "https://www.camhr.com/a/job/1"
    assert it.published_at == "2026-12-13T17:00:00+00:00" and "Acme" in it.summary
