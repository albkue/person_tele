"""One job posted on several boards counts once: same company + same normalised title."""
import re
import unicodedata

COMPANY_NOISE = re.compile(r"\b(co|ltd|plc|inc|llc|pte|corporation|company|limited)\b")
DETAIL_FIELDS = ("company", "location", "close_date", "salary", "experience_years", "published_at")


def normalize(text: str) -> str:
    """Lowercase, punctuation and symbols to spaces. Keeps Khmer vowel signs (unlike \\W)."""
    text = unicodedata.normalize("NFKC", text).casefold().replace("\u200b", "")
    return " ".join("".join(" " if unicodedata.category(c)[0] in "PSZC" else c for c in text).split())


def job_key(row: dict) -> tuple[str, str] | None:
    company = " ".join(COMPANY_NOISE.sub(" ", normalize(row.get("company") or "")).split())
    title = normalize(row["title"])
    return (company, title) if company and title else None  # unknown company: URL dedupe only


def _richness(row: dict) -> tuple[int, int]:
    return sum(bool(row.get(f)) for f in DETAIL_FIELDS), len(row.get("raw_text") or "")


def dedupe_jobs(rows: list[dict], already_sent: list[dict]) -> list[dict]:
    """Drop jobs already sent from any source; of the rest keep the most detailed copy."""
    sent = {job_key(r) for r in already_sent}
    best, unique = {}, []
    for r in rows:
        key = job_key(r)
        if key is None:
            unique.append(r)
        elif key not in sent and (key not in best or _richness(r) > _richness(best[key])):
            best[key] = r
    return unique + list(best.values())
