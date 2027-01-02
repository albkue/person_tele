from datetime import datetime

from bs4 import BeautifulSoup

from src.collectors.base import Collector, Item, Job, make_item
from src.processors.normalize import to_utc_iso


def parse_channel(source: dict, html: str) -> list[Item]:
    """Parse a public channel preview page (t.me/s/<channel>)."""
    items = []
    for m in BeautifulSoup(html, "html.parser").select(".tgme_widget_message"):
        text_el = m.select_one(".tgme_widget_message_text")
        date_el = m.select_one(".tgme_widget_message_date")
        if not text_el or not date_el or not date_el.get("href"):
            continue
        text = text_el.get_text(" ", strip=True)
        time_el = date_el.select_one("time")
        published = to_utc_iso(datetime.fromisoformat(time_el["datetime"])) if time_el else None
        item = make_item(source, text[:120], date_el["href"], text[:300], published)
        if isinstance(item, Job):
            item.raw_text = text
        items.append(item)
    return items


class TelegramChannelCollector(Collector):
    type = "telegram_channel"

    def collect(self) -> list[Item]:
        return parse_channel(self.source, self.get(self.source["url"]).text)  # t.me/s/<channel>
