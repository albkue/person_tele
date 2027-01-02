from datetime import datetime, timezone

import httpx

from src.collectors.base import Item, make_item
from src.processors.normalize import to_utc_iso

HN_ITEM = "https://hacker-news.firebaseio.com/v0/item/{}.json"
HN_PAGE = "https://news.ycombinator.com/item?id={}"
MAX_ITEMS = 30


# ponytail: only the Hacker News id-list shape is supported; add a mapper per API when a second one appears
def fetch(source: dict, client: httpx.Client) -> list[Item]:
    r = client.get(source["url"])
    r.raise_for_status()
    items = []
    for story_id in r.json()[:MAX_ITEMS]:
        d = client.get(HN_ITEM.format(story_id))
        d.raise_for_status()
        s = d.json()
        if not s or not s.get("title"):
            continue
        published = to_utc_iso(datetime.fromtimestamp(s["time"], timezone.utc)) if s.get("time") else None
        items.append(make_item(source, s["title"], s.get("url") or HN_PAGE.format(story_id), None, published))
    return items
