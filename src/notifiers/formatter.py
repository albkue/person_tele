import re
from datetime import datetime, timezone
from html import escape
from zoneinfo import ZoneInfo

TG_LIMIT = 4096
TITLE_MAX = 120
SUMMARY_MAX = 140
PPH = ZoneInfo("Asia/Phnom_Penh")


def _one_sentence(text: str) -> str:
    first = re.split(r"(?<=[.!?])\s", text.strip(), maxsplit=1)[0]
    return first if len(first) <= SUMMARY_MAX else first[: SUMMARY_MAX - 1].rstrip() + "…"


def _when(r: dict, tz: ZoneInfo, now: datetime) -> str:
    """Posted time proof: HH:MM today, 'DD Mon HH:MM' otherwise, date only if the source has no time."""
    if not r.get("published_at"):
        return ""
    t = datetime.fromisoformat(r["published_at"]).astimezone(tz)
    if t.hour == 0 and t.minute == 0:
        return f"{t:%d %b}"
    return f"{t:%H:%M}" if t.date() == now.astimezone(tz).date() else f"{t:%d %b %H:%M}"


def _card(r: dict, tz: ZoneInfo, now: datetime) -> str:
    """Two-line card: bold linked title, then source and posted time."""
    when = _when(r, tz, now)
    meta = escape(r["source_name"]) + (f" · {when}" if when else "")
    url = escape(r["canonical_url"], quote=True)
    return f'{r.get("emoji", "▪")} <a href="{url}"><b>{escape(r["title"][:TITLE_MAX])}</b></a>\n   {meta}'


def _category_text(rows: list[dict], rule: dict, key: str, tz, now, summary_items: int) -> tuple[str, list[dict]]:
    emoji = rule.get("emoji", "•")
    shown = [r for r in rows if not r.get("more")]
    more = [r for r in rows if r.get("more")]
    head = f"{emoji} <b>{escape(rule.get('label', key))}</b>"
    parts = []
    for n, r in enumerate(shown):
        card = _card(r, tz, now)
        if n < summary_items and r.get("summary"):
            card += f"\n   <i>{escape(_one_sentence(r['summary']))}</i>"
        parts.append(card)

    def render(m: list[dict]) -> str:
        body = head + "\n\n" + "\n\n".join(parts)
        if not m:
            return body
        block = "\n\n".join(_card(r, tz, now) for r in m)
        return body + f"\n\n<b>More ({len(m)})</b>\n<blockquote expandable>{block}</blockquote>"

    while len(more) > 0 and len(render(more)) > TG_LIMIT:
        more.pop()  # dropped items stay undelivered; ids are returned only for what fits
    return render(more), shown + more


def build_messages(selected: list[dict], categories: dict, header: str, tz: ZoneInfo = PPH,
                   order: list[str] | None = None, summary_items: int = 2,
                   now: datetime | None = None) -> list[tuple[str, list[int]]]:
    """One message per non-empty category: [(html_text, item_ids)].

    Shown items: one line each (emoji, bold linked title, source); 1-sentence summary for the
    first `summary_items`. Lower-ranked items go in a collapsed expandable blockquote.
    The digest header is prepended to the first message.
    """
    now = now or datetime.now(timezone.utc)
    messages: list[tuple[str, list[int]]] = []
    for key in order or list(categories):
        rows = [r for r in selected if r["category"] == key]
        if not rows:
            continue
        text, used = _category_text(rows, categories[key], key, tz, now, summary_items)
        if not messages:
            text = f"{header}\n\n{text}"
        messages.append((text, [r["id"] for r in used]))
    return messages
