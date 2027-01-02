from datetime import datetime

import httpx

from src.collectors.base import Item, make_item
from src.processors.normalize import to_utc_iso

API = "https://api.camhr.com/v1.0.0/jobs/simple/page-query"
JOB_URL = "https://www.camhr.com/a/job/{}"
PAGE_SIZE = 100


# ponytail: undocumented endpoint the CamHR site itself uses; if it breaks, source fails and is logged
def parse_jobs(source: dict, payload: dict) -> list[Item]:
    items = []
    for j in payload["data"]["result"]:
        title = (j.get("title") or "").strip()
        if not title:
            continue
        employer = (j.get("employer") or {}).get("company") or ""
        summary = f"Employer: {employer} · {j['cities']}" if j.get("cities") else f"Employer: {employer}"
        published = to_utc_iso(datetime.fromisoformat(j["pubdate"])) if j.get("pubdate") else None
        items.append(make_item(source, title, JOB_URL.format(j["id"]), summary, published))
    return items


def fetch(source: dict, client: httpx.Client) -> list[Item]:
    items = []
    for page in range(1, source.get("pages", 3) + 1):
        r = client.get(API, params={"page": page, "size": PAGE_SIZE})
        r.raise_for_status()
        items += parse_jobs(source, r.json())
    return items
