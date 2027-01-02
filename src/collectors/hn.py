"""Hacker News through the official Firebase API: best stories above `min_points`."""
from datetime import datetime, timezone

from src.collectors.base import Collector, Item, make_item
from src.processors.normalize import to_utc_iso

LIST = "https://hacker-news.firebaseio.com/v0/beststories.json"
HN_ITEM = "https://hacker-news.firebaseio.com/v0/item/{}.json"
HN_PAGE = "https://news.ycombinator.com/item?id={}"


class HackerNewsCollector(Collector):
    type = "hn"
    robots = False  # official public API

    def collect(self) -> list[Item]:
        items = []
        for story_id in self.get(LIST).json()[: self.source.get("scan", 40)]:
            s = self.get(HN_ITEM.format(story_id)).json()
            if not s or not s.get("title") or s.get("score", 0) < self.source.get("min_points", 100):
                continue
            published = to_utc_iso(datetime.fromtimestamp(s["time"], timezone.utc)) if s.get("time") else None
            items.append(make_item(self.source, s["title"], s.get("url") or HN_PAGE.format(story_id),
                                   None, published))
        return items
