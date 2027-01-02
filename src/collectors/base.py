"""Common item/job models, the polite HTTP client, and the collector registry.

A new source type is one new file in this package: subclass Collector and set `type`.
"""
import logging
import re
import time
from dataclasses import dataclass
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from src.processors.normalize import canonicalize_url, url_hash

log = logging.getLogger("digest")

USER_AGENT = "news-digest-bot/0.2 (personal, non-commercial; 2 runs a day)"
JOBS_CATEGORY = "C2_JOBS"
KHMER = re.compile(r"[\u1780-\u17ff]")

COLLECTORS: dict[str, type["Collector"]] = {}


@dataclass
class Item:
    source_name: str
    category: str
    title: str
    canonical_url: str
    summary: str | None
    published_at: str | None  # ISO-8601 UTC

    @property
    def url_hash(self) -> str:
        return url_hash(self.canonical_url)


@dataclass
class Job(Item):
    company: str | None = None
    location: str | None = None
    close_date: str | None = None  # YYYY-MM-DD
    salary: str | None = None
    experience_years: int | None = None
    language: str = "en"  # km | en
    raw_text: str = ""
    tier: str | None = None  # data | software | it, set before saving
    junior: int = 0
    skills: str = ""  # comma separated

    # names used by the job spec
    posted_date = property(lambda self: self.published_at)
    url = property(lambda self: self.canonical_url)
    source = property(lambda self: self.source_name)


def make_item(source: dict, title: str, url: str, summary: str | None,
              published_at: str | None, **job_fields) -> Item:
    """Build a Job for job sources, a plain Item otherwise."""
    title = " ".join(title.split())
    base = (source["name"], source["category"], title, canonicalize_url(url), summary, published_at)
    if source["category"] != JOBS_CATEGORY:
        return Item(*base)
    job = Job(*base, **job_fields)
    job.language = "km" if KHMER.search(title) else "en"
    return job


def _transient(e: BaseException) -> bool:
    if isinstance(e, httpx.HTTPStatusError):
        return e.response.status_code == 429 or e.response.status_code >= 500
    return isinstance(e, httpx.TransportError)


class Fetcher:
    """GET with retries, a delay between hits to the same host, and a robots.txt check."""

    def __init__(self, client: httpx.Client, delay: float = 1.5):
        self.client, self.delay = client, delay
        self._last: dict[str, float] = {}
        self._robots: dict[str, RobotFileParser] = {}

    def allowed(self, url: str) -> bool:
        p = urlsplit(url)
        origin = f"{p.scheme}://{p.netloc}"
        if origin not in self._robots:
            rp = RobotFileParser()
            r = self.client.get(origin + "/robots.txt")
            if r.status_code >= 500:
                r.raise_for_status()
            # RFC 9309: a 4xx robots.txt means there are no rules
            rp.parse(r.text.splitlines() if r.is_success else [])
            self._robots[origin] = rp
        return self._robots[origin].can_fetch(USER_AGENT, url)

    @retry(retry=retry_if_exception(_transient), stop=stop_after_attempt(3),
           wait=wait_exponential(multiplier=1, max=8), reraise=True)
    def get(self, url: str, params: dict | None = None, robots: bool = True) -> httpx.Response:
        if robots and not self.allowed(url):
            raise PermissionError(f"robots.txt disallows {url}")
        host = urlsplit(url).netloc
        wait = self._last.get(host, float("-inf")) + self.delay - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self._last[host] = time.monotonic()
        r = self.client.get(url, params=params)
        r.raise_for_status()
        return r


class Collector:
    type: str = ""
    robots = True  # False for feeds and APIs published for programs to read

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        if cls.__dict__.get("type"):
            COLLECTORS[cls.type] = cls

    def __init__(self, source: dict, fetcher: Fetcher):
        self.source, self.fetcher = source, fetcher

    def get(self, url: str, **params) -> httpx.Response:
        return self.fetcher.get(url, params or None, robots=self.robots)

    def collect(self) -> list[Item]:
        raise NotImplementedError

    def enrich(self, job: Job) -> None:
        """Fill details from the job's own page. Called only for new, relevant-looking jobs."""
