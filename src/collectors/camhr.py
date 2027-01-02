"""CamHR, through the JSON API the camhr.com site itself calls (undocumented).

List:   GET api.camhr.com/v1.0.0/jobs/simple/page-query?page=N&size=100  (all categories)
Detail: GET api.camhr.com/v1.0.0/jobs/{id}  (description, requirement, workyears, expdate)
If it breaks: open camhr.com/a/job, browser DevTools > Network > XHR, and copy the new URLs.
"""
from datetime import datetime

from bs4 import BeautifulSoup

from src.collectors.base import Collector, Item, Job, make_item
from src.processors.normalize import to_utc_iso

API = "https://api.camhr.com/v1.0.0/jobs/simple/page-query"
DETAIL_API = "https://api.camhr.com/v1.0.0/jobs/{}"
JOB_URL = "https://www.camhr.com/a/job/{}"
PAGE_SIZE = 100


def parse_jobs(source: dict, payload: dict) -> list[Item]:
    items = []
    for j in payload["data"]["result"]:
        title = (j.get("title") or "").strip()
        if not title:
            continue
        employer = (j.get("employer") or {}).get("company") or ""
        city = j.get("cities") or None
        summary = f"Employer: {employer} · {city}" if city else f"Employer: {employer}"
        published = to_utc_iso(datetime.fromisoformat(j["pubdate"])) if j.get("pubdate") else None
        label = (j.get("salaryId") or {}).get("label") or ""
        salary = label.strip() if any(c.isdigit() for c in label) else None
        items.append(make_item(source, title, JOB_URL.format(j["id"]), summary, published,
                               company=employer or None, location=city, salary=salary))
    return items


def parse_detail(job: Job, payload: dict) -> None:
    d = payload["data"]
    text = f"{d.get('description') or ''}\n{d.get('requirement') or ''}"
    job.raw_text = BeautifulSoup(text, "html.parser").get_text(" ", strip=True)
    job.close_date = (d.get("expdate") or "")[:10] or None
    job.experience_years = d.get("workyears") or None


class CamhrCollector(Collector):
    type = "camhr"
    robots = True

    def collect(self) -> list[Item]:
        items = []
        for page in range(1, self.source.get("pages", 3) + 1):
            items += parse_jobs(self.source, self.get(API, page=page, size=PAGE_SIZE).json())
        return items

    def enrich(self, job: Job) -> None:
        job_id = job.url.rsplit("/", 1)[-1]
        parse_detail(job, self.get(DETAIL_API.format(job_id)).json())
