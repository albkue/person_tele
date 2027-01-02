from datetime import datetime, timezone

import feedparser
from bs4 import BeautifulSoup

from src.collectors.base import Collector, Item, make_item
from src.processors.normalize import to_utc_iso


def parse_feed(source: dict, content: bytes | str) -> list[Item]:
    items = []
    for e in feedparser.parse(content).entries:
        link, title = e.get("link"), e.get("title")
        if not link or not title:
            continue
        ts = e.get("published_parsed") or e.get("updated_parsed")
        published = to_utc_iso(datetime(*ts[:6], tzinfo=timezone.utc)) if ts else None
        raw = e.get("summary", "")
        summary = BeautifulSoup(raw, "html.parser").get_text(" ", strip=True)[:300] or None
        if summary and summary.startswith("Article URL:"):  # hnrss boilerplate, not a description
            summary = None
        items.append(make_item(source, title, link, summary, published))
    return items


class RssCollector(Collector):
    type = "rss"
    robots = False

    def collect(self) -> list[Item]:
        return parse_feed(self.source, self.get(self.source["url"]).content)
