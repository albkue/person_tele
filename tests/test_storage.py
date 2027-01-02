from src.collectors.base import Item
from src.storage import SqliteStorage as Storage


def item(url):
    return Item("s", "A", "t", url, None, "2026-01-01T00:00:00+00:00")


def test_dedupe_and_delivery_tracking():
    db = Storage(":memory:")
    assert db.insert_items([item("http://a"), item("http://a"), item("http://b")]) == 2
    assert db.insert_items([item("http://a")]) == 0
    rows = db.undelivered()
    db.mark_delivered([rows[0]["id"]])
    assert len(db.undelivered()) == 1
    assert db.insert_items([item("http://a"), item("http://b")]) == 0  # delivered never resurfaces


def test_health_streak_resets():
    db = Storage(":memory:")
    assert db.record_health("s", "boom") == 1
    assert db.record_health("s", "boom") == 2
    assert db.record_health("s", None) == 0
