"""Jobify.works, through the public API its site calls.

List:   GET api-v1.jobify.works/api/v1/jobposts?page=1   (newest first)
Detail: GET api-v1.jobify.works/api/v1/jobposts/{id}     (responsible, exp_year)
Job page: jobify.works/jobs/{id}
If it breaks: open jobify.works/jobs, browser DevTools > Network > XHR, and copy the new URLs.
"""
import re
from datetime import datetime

from bs4 import BeautifulSoup

from src.collectors.base import Collector, Item, Job, make_item
from src.processors.normalize import to_utc_iso

JOB_URL = "https://jobify.works/jobs/{}"
# years assumed from the level when the post gives none
LEVEL_YEARS = {"senior": 5, "medium": 3}


def parse_jobs(source: dict, payload: dict) -> list[Item]:
    items = []
    for j in payload["job_posts"]["data"]:
        level = j.get("job_level") or ""
        skills = ", ".join(j.get("skills") or [])
        company = j.get("company_name") or None  # empty when Jobify recruits for an unnamed client
        city = j.get("city_province") or None
        entry = "Entry level. " if re.search(r"junior|entry|intern|fresh", level, re.I) else ""
        items.append(make_item(
            source, j["job_title"], JOB_URL.format(j["id"]), f"{level} · {city}",
            to_utc_iso(datetime.fromisoformat(j["created_at"])),
            company=company, location=city, close_date=(j.get("closing_date") or "")[:10] or None,
            salary=j.get("salary") if j.get("max_salary") else None,
            experience_years=next((y for k, y in LEVEL_YEARS.items() if k in level.lower()), None),
            raw_text=f"{entry}{skills}"))
    return items


def parse_detail(job: Job, payload: dict) -> None:
    d = payload["job_post"]
    text = " ".join(str(d.get(k) or "") for k in ("excerpt", "responsible", "requirement"))
    job.raw_text += " " + BeautifulSoup(text, "html.parser").get_text(" ", strip=True)
    if years := re.match(r"\s*(\d+)", d.get("exp_year") or ""):
        job.experience_years = int(years.group(1))


class JobifyCollector(Collector):
    type = "jobify"
    robots = True

    def collect(self) -> list[Item]:
        return parse_jobs(self.source, self.get(self.source["url"]).json())

    def enrich(self, job: Job) -> None:
        job_id = job.url.rsplit("/", 1)[-1]
        parse_detail(job, self.get(f"{self.source['url'].split('?')[0]}/{job_id}").json())
