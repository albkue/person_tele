import time
from dataclasses import dataclass

from src.processing.normalize import canonicalize_url, url_hash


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


def make_item(source: dict, title: str, url: str, summary: str | None,
              published_at: str | None) -> Item:
    return Item(source["name"], source["category"], title.strip(),
                canonicalize_url(url), summary, published_at)


def with_retry(fn, attempts: int = 3, base_delay: float = 1.0):
    """Call fn(); retry with exponential backoff, re-raise the last error."""
    for i in range(attempts):
        try:
            return fn()
        except Exception:
            if i == attempts - 1:
                raise
            time.sleep(base_delay * 2 ** i)
