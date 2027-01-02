"""hrkhmer.com, through its WordPress REST API. Covers the Khmer-language posts.

List: GET hrkhmer.com/wp-json/wp/v2/jobs?per_page=50&_embed=wp:term
      (title, body, date, location term and days-until-closing all in one call)
If it breaks: open /wp-json/wp/v2/types and look for the post type that holds jobs.
"""
import re
from datetime import datetime, timedelta
from html import unescape

from bs4 import BeautifulSoup

from src.collectors.base import Collector, Item, make_item
from src.processors.normalize import to_utc_iso


def parse_jobs(source: dict, payload: list[dict]) -> list[Item]:
    items = []
    for p in payload:
        title = unescape(p["title"]["rendered"])
        # titles are "Position – town | province | COMPANY"
        parts = [x.strip() for x in title.split("|")]
        company = parts[-1] if len(parts) > 1 else None
        posted = datetime.fromisoformat(p["date_gmt"])
        days = str(p.get("civi-jobs_days_closing") or "")
        close = (posted + timedelta(days=int(days))).date().isoformat() if days.isdigit() else None
        text = BeautifulSoup(p["content"]["rendered"], "html.parser").get_text(" ", strip=True)
        terms = [t for group in p.get("_embedded", {}).get("wp:term", []) for t in group]
        location = ", ".join(unescape(t["name"]) for t in terms
                             if t.get("taxonomy") == "jobs-location") or None
        salary = re.search(r"Salary:\W*((?:\$|USD)?\s?\d[\d,.]*[^📍📌*]{0,20})", text)
        items.append(make_item(
            source, parts[0], p["link"], f"{company} · {location}", to_utc_iso(posted),
            company=company, location=location, close_date=close, raw_text=text,
            salary=salary.group(1).strip() if salary else None))
    return items


class HrKhmerCollector(Collector):
    type = "hrkhmer"
    robots = False  # public REST API

    def collect(self) -> list[Item]:
        return parse_jobs(self.source, self.get(self.source["url"]).json())
