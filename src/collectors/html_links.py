import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from src.collectors.base import Collector, Item, make_item


def parse_links(source: dict, html: str) -> list[Item]:
    """One item per link matching source['link_selector'].

    Title is the link text cut at the first match of source['title_cut'] (regex).
    No publish date on such pages; the ranker falls back to first-seen time.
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
        items.append(make_item(source, title, urljoin(source["url"], href), None, None))
    return items


class HtmlLinksCollector(Collector):
    type = "html_links"

    def collect(self) -> list[Item]:
        return parse_links(self.source, self.get(self.source["url"]).text)
