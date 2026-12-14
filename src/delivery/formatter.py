from datetime import datetime
from html import escape
from zoneinfo import ZoneInfo

TG_LIMIT = 4096
SNIPPET = 160


def _posted(r: dict, tz: ZoneInfo) -> str:
    if not r.get("published_at"):
        return ""
    t = datetime.fromisoformat(r["published_at"]).astimezone(tz)
    date_only = t.hour == 0 and t.minute == 0  # some sources only give a day
    return f" · posted {t:%d %b}" + ("" if date_only else f" {t:%H:%M}")


def _item_html(r: dict, tz: ZoneInfo) -> str:
    line = f'• <a href="{escape(r["canonical_url"], quote=True)}">{escape(r["title"][:200])}</a>'
    if r.get("summary"):
        line += f"\n  {escape(r['summary'][:SNIPPET])}"
    return line + f"\n  <i>{escape(r['source_name'])}{_posted(r, tz)}</i>"


def build_messages(selected: list[dict], categories: dict, header: str,
                   tz: ZoneInfo = ZoneInfo("Asia/Phnom_Penh")) -> list[tuple[str, list[int]]]:
    """Group by category, pack into <=4096-char messages split at item boundaries.

    Returns [(html_text, item_ids)] so each message's items can be marked delivered once sent.
    """
    blocks: list[tuple[str, int]] = []  # (text, item_id)
    seen_cat = None
    for r in selected:
        text = _item_html(r, tz)
        if r["category"] != seen_cat:
            seen_cat = r["category"]
            label = categories[seen_cat].get("label", seen_cat)
            text = f"\n<b>{escape(label)}</b>\n{text}"
        blocks.append((text, r["id"]))

    messages: list[tuple[str, list[int]]] = []
    cur, ids = header, []
    for text, item_id in blocks:
        if len(cur) + len(text) + 1 > TG_LIMIT and ids:
            messages.append((cur, ids))
            cur, ids = "", []
        cur += ("\n" if cur else "") + text
        ids.append(item_id)
    if ids:
        messages.append((cur, ids))
    return messages
