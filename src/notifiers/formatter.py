"""Turn selected rows into Telegram HTML messages: one line per item, split between items."""
from html import escape

TG_LIMIT = 4096
TITLE_MAX = 120
BUTTONS = (("s", "💾 Save"), ("a", "✅ Applied"), ("i", "🙈 Ignore"))


def _line(emoji: str, r: dict) -> str:
    url = escape(r["canonical_url"], quote=True)
    tag = escape(r.get("tag") or r["source_name"])
    return f'{emoji} <a href="{url}"><b>{escape(r["title"][:TITLE_MAX])}</b></a> ({tag})'


def _render(chunk: list[tuple]) -> str:
    """chunk: (text, item_id, collapsed). Consecutive collapsed lines share one blockquote."""
    out, quote = [], []
    for text, _, collapsed in chunk:
        if collapsed:
            quote.append(text)
            continue
        if quote:
            out.append(f"<blockquote expandable>{chr(10).join(quote)}</blockquote>")
            quote = []
        out.append(text)
    if quote:
        out.append(f"<blockquote expandable>{chr(10).join(quote)}</blockquote>")
    return "\n".join(out)


def pack(segments: list[tuple]) -> list[tuple[str, list[int]]]:
    """Fill messages up to TG_LIMIT, never cutting an item. Headings (id None) stay with the next item."""
    messages, chunk, heading = [], [], []
    for seg in segments:
        if seg[1] is None:
            heading.append(seg)
            continue
        if chunk and len(_render(chunk + heading + [seg])) > TG_LIMIT:
            messages.append(chunk)
            chunk = []
        chunk += heading + [seg]
        heading = []
    if chunk:
        messages.append(chunk)
    return [(_render(c), [i for _, i, _ in c if i is not None]) for c in messages]


def build_news(rows: list[dict], categories: dict, header: str = "") -> list[tuple[str, list[int], None]]:
    """Visible items grouped by category, the lower-ranked ones collapsed at the end."""
    if not rows:
        return []
    segments = [(header, None, False)] if header else []
    more = []
    for key, rule in categories.items():
        mine = [r for r in rows if r["category"] == key]
        emoji = rule.get("emoji", "▪")
        shown = [r for r in mine if not r.get("more")]
        if shown:
            segments.append((f"\n{emoji} <b>{escape(rule.get('label', key))}</b>", None, False))
            segments += [(_line(emoji, r), r["id"], False) for r in shown]
        more += [(_line(emoji, r), r["id"], True) for r in mine if r.get("more")]
    if more:
        segments.append((f"\n<b>More ({len(more)})</b>", None, False))
        segments += more
    return [(text, ids, None) for text, ids in pack(segments)]


def job_keyboard(numbered: dict[int, int], ids: list[int]) -> dict:
    """One button row per job: 'n 💾 / n ✅ / n 🙈'."""
    return {"inline_keyboard": [
        [{"text": f"{numbered[i]} {label}", "callback_data": f"{code}:{i}"} for code, label in BUTTONS]
        for i in ids]}


def build_jobs(rows: list[dict], header: str = "") -> list[tuple[str, list[int], dict]]:
    """Rows arrive already ordered (data first); numbers tie each line to its buttons."""
    if not rows:
        return []
    numbered = {r["id"]: n for n, r in enumerate(rows, 1)}
    segments = [(header, None, False)] if header else []
    segments.append(("\n💼 <b>Jobs</b>", None, False))
    segments += [(f"{numbered[r['id']]}. {_line(r.get('emoji', '▪'), r)}", r["id"], bool(r.get("more")))
                 for r in rows]
    return [(text, ids, job_keyboard(numbered, ids)) for text, ids in pack(segments)]
