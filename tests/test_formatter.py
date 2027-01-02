from datetime import datetime, timezone

from src.notifiers.formatter import TG_LIMIT, build_messages

CATS = {"A": {"label": "Tech <&>", "emoji": "💻"}, "B": {"label": "Jobs", "emoji": "💼"},
        "E": {"label": "Empty", "emoji": "🏢"}}
NOW = datetime(2026, 1, 1, 6, tzinfo=timezone.utc)  # 13:00 in Phnom Penh


def row(i, cat="A", title="t", summary="Short one. Second sentence.", more=False, pub=None):
    return {"id": i, "category": cat, "title": title, "summary": summary, "more": more,
            "published_at": pub, "source_name": "src", "canonical_url": f"http://x.com/{i}?a=1&b=2"}


def test_one_message_per_nonempty_category_with_header_once():
    msgs = build_messages([row(1, "A"), row(2, "B")], CATS, "HDR", now=NOW)
    assert len(msgs) == 2
    assert msgs[0][0].startswith("HDR") and "HDR" not in msgs[1][0]
    assert "💻 <b>Tech &lt;&amp;&gt;</b>" in msgs[0][0] and "Empty" not in "".join(t for t, _ in msgs)


def test_line_format_escaping_and_summary_only_for_top_n():
    rows = [row(i, title="<x> & y") for i in range(4)]
    (text, _), = build_messages(rows, CATS, "h", summary_items=2, now=NOW)
    assert '▪ <a href="http://x.com/0?a=1&amp;b=2"><b>&lt;x&gt; &amp; y</b></a>\n   src' in text
    assert text.count("<i>Short one.</i>") == 2  # first sentence only, top 2 only


def test_more_is_collapsed_blockquote_without_summaries():
    rows = [row(1), row(2, more=True)]
    (text, ids), = build_messages(rows, CATS, "h", summary_items=5, now=NOW)
    assert "<blockquote expandable>" in text and ids == [1, 2]
    assert text.split("<blockquote expandable>")[1].count("<i>") == 0


def test_overflowing_more_items_are_trimmed_and_not_reported_as_sent():
    rows = [row(0)] + [row(i, title="T" * 120, more=True) for i in range(1, 80)]
    (text, ids), = build_messages(rows, CATS, "h", now=NOW)
    assert len(text) <= TG_LIMIT and 0 in ids and len(ids) < 80


def test_order_and_posted_time():
    rows = [row(1, "A", pub="2026-01-01T03:30:00+00:00"), row(2, "B", pub="2025-12-31T17:00:00+00:00")]
    msgs = build_messages(rows, CATS, "h", order=["B", "A"], now=NOW)
    assert msgs[0][1] == [2] and "\n   src · 01 Jan" in msgs[0][0]  # date-only source
    assert "\n   src · 10:30" in msgs[1][0]  # today, local time
