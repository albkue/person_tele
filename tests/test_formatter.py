from src.delivery.formatter import TG_LIMIT, build_messages

CATS = {"A": {"label": "Tech <&>"}}


def row(i, title="t", summary="s"):
    return {"id": i, "category": "A", "title": title, "summary": summary,
            "source_name": "src", "canonical_url": f"http://x.com/{i}?a=1&b=2"}


def test_escapes_html():
    (text, ids), = build_messages([row(1, title="<b>x & y</b>")], CATS, "hdr")
    assert "<b>x" not in text and "&lt;b&gt;x &amp; y&lt;/b&gt;" in text
    assert "Tech &lt;&amp;&gt;" in text and "a=1&amp;b=2" in text


def test_splits_within_limit_and_keeps_all_ids():
    rows = [row(i, title="T" * 200, summary="S" * 160) for i in range(40)]
    msgs = build_messages(rows, CATS, "hdr")
    assert len(msgs) > 1
    assert all(len(t) <= TG_LIMIT for t, _ in msgs)
    assert sorted(i for _, ids in msgs for i in ids) == list(range(40))


def test_posted_time_shown_in_local_tz():
    r = {**row(1), "published_at": "2026-01-01T03:30:00+00:00"}
    (text, _), = build_messages([r], CATS, "h")
    assert "posted 01 Jan 10:30" in text
    r["published_at"] = "2025-12-31T17:00:00+00:00"  # midnight in Phnom Penh = date only
    (text, _), = build_messages([r], CATS, "h")
    assert "posted 01 Jan</i>" in text
