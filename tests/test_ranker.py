from datetime import datetime, timezone

from src.processing.ranker import select

NOW = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
CATS = {
    "A": {"max_items": 2, "include_keywords": ["go", "kafka"], "exclude_keywords": ["nft"]},
    "B": {"max_items": 5, "include_keywords": [], "exclude_keywords": []},
}


def row(i, cat, title, pub="2026-01-01T11:00:00+00:00", src="s"):
    return {"id": i, "category": cat, "title": title, "summary": None,
            "published_at": pub, "source_name": src, "canonical_url": f"http://x/{i}"}


def test_include_exclude_and_word_boundary():
    rows = [row(1, "A", "Learning Go"), row(2, "A", "Google news"), row(3, "A", "Go nft"),
            row(4, "B", "anything")]
    ids = [r["id"] for r in select(rows, CATS, {}, 15, NOW)]
    assert ids == [1, 4]


def test_category_cap_total_cap_and_weight():
    rows = [row(i, "A", "go kafka") for i in range(5)]
    assert len(select(rows, CATS, {}, 15, NOW)) == 2
    rows = [row(1, "A", "go"), row(2, "A", "go kafka"), row(3, "B", "x"), row(4, "B", "y")]
    assert len(select(rows, CATS, {}, 3, NOW)) == 3  # total cap
    assert sorted(r["category"] for r in select(rows, CATS, {}, 2, NOW)) == ["A", "B"]  # round-robin


def test_more_bucket_holds_the_overflow():
    rows = [row(i, "B", "x") for i in range(6)]
    cats = {"B": {"max_items": 2}}
    out = select(rows, cats, {}, 10, NOW, more_per_category=3)
    assert [r["more"] for r in out] == [False, False, True, True, True]


def test_boost_ranks_but_never_requires():
    cats = {"J": {"max_items": 5, "include_keywords": ["developer"], "exclude_keywords": ["senior"],
                  "boost_keywords": ["intern"]}}
    rows = [row(1, "J", "Developer"), row(2, "J", "Developer intern"), row(3, "J", "Senior developer"),
            row(4, "J", "Accountant intern")]
    assert [r["id"] for r in select(rows, cats, {}, 15, NOW)] == [2, 1]


def test_freshness_window_and_per_source_override():
    rows = [row(1, "B", "fresh", pub="2026-01-01T10:00:00+00:00"),
            row(2, "B", "stale", pub="2025-12-31T10:00:00+00:00"),
            row(3, "B", "dateonly", pub="2025-12-31T17:00:00+00:00", src="slow")]
    ids = [r["id"] for r in select(rows, CATS, {}, 15, NOW, max_age_hours=14, source_age={"slow": 36})]
    assert sorted(ids) == [1, 3]
