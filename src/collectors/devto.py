"""Dev.to public API, most-reacted articles of the last day.

GET dev.to/api/articles?top=1&per_page=N   (`top` = days; results are ordered by reactions)
If it breaks: see developers.forem.com/api for the current articles endpoint.
"""
from datetime import datetime

from src.collectors.base import Collector, Item, make_item
from src.processors.normalize import to_utc_iso


class DevToCollector(Collector):
    type = "devto"
    robots = False  # public API

    def collect(self) -> list[Item]:
        articles = sorted(self.get(self.source["url"]).json(),
                          key=lambda a: a.get("public_reactions_count", 0), reverse=True)
        return [make_item(self.source, a["title"], a["url"], a.get("description") or None,
                          to_utc_iso(datetime.fromisoformat(a["published_timestamp"])))
                for a in articles]
