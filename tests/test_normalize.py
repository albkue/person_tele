from datetime import datetime, timedelta, timezone

from src.processing.normalize import canonicalize_url, to_utc_iso, url_hash


def test_strips_tracking_and_fragment():
    assert (canonicalize_url("HTTPS://Example.com/a/?utm_source=x&id=1&fbclid=z#top")
            == "https://example.com/a?id=1")


def test_same_story_same_hash():
    a = canonicalize_url("https://x.com/p/?utm_medium=a")
    b = canonicalize_url("https://x.com/p")
    assert url_hash(a) == url_hash(b)


def test_to_utc_converts_offset():
    dt = datetime(2026, 1, 1, 7, 0, tzinfo=timezone(timedelta(hours=7)))
    assert to_utc_iso(dt) == "2026-01-01T00:00:00+00:00"
