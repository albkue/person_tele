from src.notifiers.formatter import TG_LIMIT, build_jobs, build_news

CATS = {"A": {"label": "Tech <&>", "emoji": "💻"}, "E": {"label": "Empty", "emoji": "🏢"}}


def row(i, title="t", more=False, **kw):
    return {"id": i, "category": "A", "title": title, "more": more, "source_name": "src",
            "canonical_url": f"http://x.com/{i}?a=1&b=2", **kw}


def test_one_line_per_item_with_escaping_and_tag():
    ((text, ids, keyboard),) = build_news([row(1, "<x> & ខ្មែរ", tag="HN")], CATS, "HDR")
    assert text.startswith("HDR") and "💻 <b>Tech &lt;&amp;&gt;</b>" in text and "Empty" not in text
    assert '💻 <a href="http://x.com/1?a=1&amp;b=2"><b>&lt;x&gt; &amp; ខ្មែរ</b></a> (HN)' in text
    assert ids == [1] and keyboard is None


def test_lower_ranked_items_are_collapsed():
    ((text, ids, _),) = build_news([row(1), row(2, more=True)], CATS)
    assert text.split("<blockquote expandable>")[1].count("<a ") == 1 and ids == [1, 2]


def test_long_digest_splits_between_items_and_loses_none():
    rows = [row(i, "ក" * 120, more=i > 10) for i in range(60)]
    messages = build_news(rows, CATS, "HDR")
    assert len(messages) > 1 and [i for _, ids, _ in messages for i in ids] == list(range(60))
    for text, ids, _ in messages:
        assert len(text) <= TG_LIMIT
        assert text.count("<a ") == text.count("</a>") == len(ids)
        assert text.count("<blockquote expandable>") == text.count("</blockquote>")


def test_jobs_are_numbered_and_each_has_buttons():
    ((text, ids, keyboard),) = build_jobs([row(7, emoji="📊"), row(9, emoji="💻")], "H")
    assert "1. 📊 <a " in text and "2. 💻 <a " in text and ids == [7, 9]
    assert [b["callback_data"] for b in keyboard["inline_keyboard"][1]] == ["s:9", "a:9", "i:9"]
