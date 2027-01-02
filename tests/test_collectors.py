import httpx
import pytest

from src.collectors import COLLECTORS
from src.collectors.base import Fetcher, Job
from src.collectors.bongthom import BongThomCollector
from src.collectors.camhr import CamhrCollector, parse_detail
from src.config import load_config
from src.main import collect
from src.storage import SqliteStorage as Storage

SRC = {"name": "s", "category": "C2_JOBS", "url": "https://x.com/rss.xml", "type": "bongthom"}
RSS = """<rss><channel><item><title>Data Engineer</title><link>https://x.com/j/1</link>
<description><![CDATA[<strong>Employer:</strong> ACME Bank<br/>]]></description></item></channel></rss>"""
PAGE = '<time datetime="2027-02-01">1 Feb</time><div class="break-word panel">SQL, Phnom Penh</div>'


def fetcher(handler):
    return Fetcher(httpx.Client(transport=httpx.MockTransport(handler)), delay=0)


def site(request):
    body = {"/robots.txt": "User-agent: *\nDisallow: /secret", "/rss.xml": RSS}.get(request.url.path, PAGE)
    return httpx.Response(200, text=body)


def test_every_configured_source_type_has_a_collector():
    assert {s["type"] for s in load_config()["sources"]} <= set(COLLECTORS)


def test_bongthom_list_then_detail():
    c = BongThomCollector(SRC, fetcher(site))
    (job,) = c.collect()
    c.enrich(job)
    assert isinstance(job, Job) and job.company == "ACME Bank"
    assert (job.close_date, job.location) == ("2027-02-01", "Phnom Penh")


def test_camhr_detail():
    job = Job("s", "C2_JOBS", "t", "u", None, None)
    parse_detail(job, {"data": {"description": "<p>SQL</p>", "requirement": "Spark",
                                "expdate": "2027-01-29T23:00:00+0700", "workyears": 5}})
    assert (job.raw_text, job.close_date, job.experience_years) == ("SQL Spark", "2027-01-29", 5)


def test_robots_disallow_is_respected():
    with pytest.raises(PermissionError):
        fetcher(site).get("https://x.com/secret/1")


def test_missing_robots_allows():
    assert CamhrCollector(SRC, fetcher(lambda r: httpx.Response(401))).fetcher.allowed("https://x.com/a")


def test_failing_source_does_not_stop_others_and_alerts_once_on_third_zero():
    def handler(request):
        return httpx.Response(404) if request.url.host == "bad.com" else site(request)

    sources = [SRC | {"name": "bad", "url": "https://bad.com/rss.xml"}, SRC]
    db, alerts = Storage(":memory:"), []
    for _ in range(4):
        ok, failed, _, _, new_alerts = collect(sources, fetcher(handler), db, load_config()["jobs"])
        alerts += new_alerts
    assert (ok, failed) == (1, 1) and len(alerts) == 1 and "bad" in alerts[0]


def test_jobify_list_and_detail():
    from src.collectors.jobify import parse_detail as detail, parse_jobs
    post = {"id": 7, "job_title": "Data Engineer", "created_at": "2026-12-08T02:36:45.000Z",
            "closing_date": "2027-04-30T00:00:00.000Z", "job_level": "Senior Level", "city_province": "Phnom Penh",
            "salary": "$1500 ~ $2500", "max_salary": 2500, "skills": ["Docker"], "company_name": None}
    (job,) = parse_jobs(SRC, {"job_posts": {"data": [post]}})
    assert (job.url, job.close_date, job.experience_years) == ("https://jobify.works/jobs/7", "2027-04-30", 5)
    detail(job, {"job_post": {"responsible": "<p>SQL</p>", "exp_year": "1 Year +"}})
    assert job.experience_years == 1 and "Docker SQL" in job.raw_text
