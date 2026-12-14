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
