import re
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

from src.ingestion.base import Item, make_item
from src.storage import now_utc


def parse_links(source: dict, html: str) -> list[Item]:
    """One item per link matching source['link_selector'].

    Title is the link text cut at the first match of source['title_cut'] (regex).
    No publish date on such pages, so first-seen time stands in (dedupe keeps it stable).
    """
    cut = re.compile(source["title_cut"]) if source.get("title_cut") else None
    seen, items = set(), []
    for a in BeautifulSoup(html, "html.parser").select(source["link_selector"]):
        href = a.get("href")
        title = a.get_text(" ", strip=True)
        if cut:
            title = cut.split(title, maxsplit=1)[0].strip()
        if not href or not title or href in seen:
            continue
        seen.add(href)
        items.append(make_item(source, title, urljoin(source["url"], href), None, now_utc()))
    return items


def fetch(source: dict, client: httpx.Client) -> list[Item]:
    r = client.get(source["url"])
    r.raise_for_status()
    return parse_links(source, r.text)
