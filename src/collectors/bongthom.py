"""BongThom.

List:   GET bongthom.com/rss.xml (latest ~200 jobs, every category). The category pages
        (Computer - Programming etc.) are drawn by JavaScript, so keywords do that job.
Detail: job page; `time[datetime]` is the closing date, `.break-word.panel` the body.
If it breaks: check rss.xml still lists <item>, then re-inspect those two selectors.
"""
import re

import feedparser
from bs4 import BeautifulSoup

from src.collectors.base import Collector, Item, Job, make_item
from src.collectors.rss import parse_feed


def parse_detail(job: Job, html: str) -> None:
    soup = BeautifulSoup(html, "html.parser")
    closing = soup.select_one("time[datetime]")
    job.close_date = closing["datetime"][:10] if closing else None
    job.raw_text = " ".join(p.get_text(" ", strip=True) for p in soup.select(".break-word.panel"))
    place = re.search(r"Phnom Penh|Remote", job.raw_text, re.I)
    job.location = place.group() if place else None


class BongThomCollector(Collector):
    type = "bongthom"

    def collect(self) -> list[Item]:
        content = self.get(self.source["url"]).content
        companies = {e.get("link"): re.search(r"Employer:</strong>\s*([^<]+)", e.get("summary", ""))
                     for e in feedparser.parse(content).entries}
        jobs = parse_feed(self.source, content)
        by_url = {make_item(self.source, "x", u, None, None).url: m.group(1).strip()
                  for u, m in companies.items() if u and m}
        for job in jobs:
            job.company = by_url.get(job.url)
        return jobs

    def enrich(self, job: Job) -> None:
        parse_detail(job, self.get(job.url).text)
