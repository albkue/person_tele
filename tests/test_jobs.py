import logging
from datetime import date, datetime, timezone

import pytest

from src.config import load_config
from src.processors.filter import select_jobs, title_relevant
from src.processors.keywords import found
from src.processors.score import score, tier_of, years_required

CFG = load_config()["jobs"]
NOW = datetime(2027, 1, 2, tzinfo=timezone.utc)


def job(title, **kw):
    return {"title": title, "source_name": "s", "published_at": NOW.isoformat(), **kw}


def pick(*jobs, cfg=CFG):
    return select_jobs(list(jobs), cfg, NOW, date(2027, 1, 2), 14)


def test_short_capitals_and_khmer_matching():
    assert found("IT Officer", "IT") and not found("make it work", "IT")
    assert found("ត្រូវការអ្នកវិភាគទិន្នន័យ", "ទិន្នន័យ")


@pytest.mark.parametrize("title,tier", [
    ("Data Analyst Intern", "data"), ("Junior Backend Developer", "software"),
    ("IT Support", "it"), ("បុគ្គលិកព័ត៌មានវិទ្យា", "it"), ("មន្ត្រីវិភាគទិន្នន័យ", "data"),
])
def test_tiers(title, tier):
    assert tier_of(title, CFG)["name"] == tier


@pytest.mark.parametrize("title", [
    "Senior Data Engineer", "IT Manager", "Data Entry Clerk", "Sales Executive", "ប្រធានផ្នែកព័ត៌មានវិទ្យា",
    "បុគ្គលិកបញ្ចូលទិន្នន័យ", "Accountant",
])
def test_rejected_titles(title):
    assert not title_relevant(title, CFG) and pick(job(title)) == []


def test_score_parts_and_skill_cap():
    row = job("Data Engineer Intern", location="Phnom Penh", salary="$300",
              raw_text="SQL Python Spark Kafka Airflow dbt Docker AWS")
    assert score(row, tier_of(row["title"], CFG), CFG)[0] == 5 + 3 + 6 + 1 + 1


@pytest.mark.parametrize("text,years", [
    ("At least 3 years of working experience", 3), ("Experience: 5 years", 5), ("1-2 years experience", 1),
    ("មានបទពិសោធន៍ ៣ ឆ្នាំ", 3), ("Age 18 to 35 years", 0),
])
def test_years_required(text, years):
    assert years_required({"raw_text": text}) == years


def test_jobs_asking_too_much_experience_are_dropped():
    assert pick(job("Data Analyst", raw_text="Minimum 2 years experience")) == []
    assert pick(job("Data Analyst", raw_text="1-2 years experience"))
    assert pick(job("Data Analyst", experience_years=3)) == []


def test_data_first_then_score_with_overflow_collapsed():
    out = pick(job("Junior Developer"), job("Data Analyst"), job("ML Engineer Intern"),
               cfg={**CFG, "max_shown": 2})
    assert [r["title"] for r in out] == ["ML Engineer Intern", "Data Analyst", "Junior Developer"]
    assert [r["more"] for r in out] == [False, False, True]
    assert out[0]["emoji"] == "📊"


def test_closed_and_low_score_are_dropped_with_reason(caplog):
    with caplog.at_level(logging.INFO, logger="digest"):
        assert pick(job("Data Analyst", close_date="2027-01-01"), job("IT Support")) == []
    assert "closed 2027-01-01" in caplog.text and "score 1 < 2" in caplog.text
