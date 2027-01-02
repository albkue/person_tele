"""Rule-based job score. Weights and keywords live in config/jobs.yaml."""
import re

from src.processors.keywords import first_match, found

# "3+ years of experience", "at least 2 years working experience", "experience: 5 years",
# "បទពិសោធន៍ ៣ ឆ្នាំ". \d also matches Khmer digits.
YEARS = [
    re.compile(r"(\d+)\s*(?:\+|(?:-|–|to)\s*\d+)?\s*years?['’]?(?:\s+[\w/&-]+){0,4}?\s+experience", re.I),
    re.compile(r"experience\D{0,25}?(\d+)\s*(?:\+|(?:-|–|to)\s*\d+)?\s*years?", re.I),
    re.compile(r"បទពិសោធន៍[^\d]{0,30}(\d+)\s*(?:[-–]\s*\d+\s*)?ឆ្នាំ"),
]


def tier_of(title: str, cfg: dict) -> dict | None:
    return next((t for t in cfg["tiers"] if first_match(title, {"en": t["en"], "km": t["km"]})), None)


def years_required(job: dict) -> int:
    if job.get("experience_years"):
        return job["experience_years"]
    text = job.get("raw_text") or ""
    return next((int(m.group(1)) for p in YEARS if (m := p.search(text))), 0)


def is_junior(title: str, body: str, cfg: dict) -> bool:
    return bool(first_match(title, cfg["level"]["title"]) or first_match(body, cfg["level"]["description"]))


def skills_in(text: str, cfg: dict) -> list[str]:
    return [s for s in cfg["skills"] if found(text, s)]


def score(job: dict, tier: dict, cfg: dict) -> tuple[int, list[str]]:
    w, title, body = cfg["weights"], job["title"], job.get("raw_text") or ""
    total, why = tier["score"], [f"{tier['name']} +{tier['score']}"]

    def add(points: int, label: str) -> None:
        nonlocal total
        total += points
        why.append(f"{label} {points:+d}")

    if is_junior(title, body, cfg):
        add(w["level_fit"], "entry level")
    if years_required(job) >= w["experienced_years"]:
        add(w["experienced"], "experienced")
    skills = skills_in(f"{title} {body}", cfg)
    if skills:
        add(min(len(skills) * w["skill"], w["skill_cap"]), "skills " + ",".join(skills))
    if first_match(f"{job.get('location') or ''} {title} {job.get('summary') or ''}", cfg["locations"]):
        add(w["location"], "location")
    if job.get("salary") or re.search(r"\$\s?\d{2,}", body):
        add(w["salary"], "salary")
    return total, why
